"""Run every safety check at the same time and print one summary.

uv run python scripts/check.py           all checks
uv run python scripts/check.py --quick   skips the check that needs internet
"""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT_SECONDS = 180
MAX_LINES_SHOWN = 30


class Check(NamedTuple):
    name: str
    command: list[str]
    needs_internet: bool = False


class Result(NamedTuple):
    name: str
    passed: bool
    seconds: float
    output: str


def python(*arguments: str) -> list[str]:
    return [sys.executable, *arguments]


CHECKS = [
    Check("Code rules and security lint", python("-m", "ruff", "check", ".")),
    Check("Formatting", python("-m", "ruff", "format", "--check", ".")),
    Check("Types", python("-m", "mypy")),
    Check("Tests", python("-m", "pytest")),
    Check("Secret scan", python("scripts/scan_secrets.py")),
    Check("Known vulnerabilities", python("-m", "pip_audit", "--progress-spinner=off"), True),
]


def run_check(check: Check, timeout: float = TIMEOUT_SECONDS) -> Result:
    start = time.monotonic()
    try:
        done = subprocess.run(  # noqa: S603 - commands are the fixed list above
            check.command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        passed, output = done.returncode == 0, done.stdout + done.stderr
    except subprocess.TimeoutExpired:
        passed, output = False, f"Stopped after {timeout:.0f} seconds"
    return Result(check.name, passed, time.monotonic() - start, output.strip())


def main(arguments: list[str]) -> int:
    quick = "--quick" in arguments
    checks = [check for check in CHECKS if not (quick and check.needs_internet)]
    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        results = list(pool.map(run_check, checks))

    for result in results:
        print(f"{'PASS' if result.passed else 'FAIL'}  {result.name} ({result.seconds:.1f}s)")
    if quick:
        print("SKIP  Known vulnerabilities (--quick)")
    failed = [result for result in results if not result.passed]
    for result in failed:
        # The end of the output holds the actual error; the rest is usually noise.
        last_lines = "\n".join(result.output.splitlines()[-MAX_LINES_SHOWN:])
        print(f"\n--- {result.name} ---\n{last_lines}")
    print(f"\n{len(results) - len(failed)} of {len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
