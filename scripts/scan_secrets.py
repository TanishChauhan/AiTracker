"""Find passwords and API keys before they reach the public repository.

Looks at every file Git tracks or could add. It reports the file and line only,
never the secret itself, because check output is public on GitHub.
"""

import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent

PATTERNS: dict[str, re.Pattern[str]] = {
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
    "Groq API key": re.compile(r"\bgsk_[0-9A-Za-z]{20,}"),
    "Anthropic API key": re.compile(r"\bsk-ant-[0-9A-Za-z_-]{20,}"),
    "Langfuse secret key": re.compile(r"\bsk-lf-[0-9a-f-]{20,}"),
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[0-9A-Za-z]{30,}|github_pat_\w{30,})"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Private key": re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
    # Local test databases use throwaway passwords, so localhost is allowed.
    "Database password": re.compile(
        r"\bpostgres(?:ql)?://[^\s:/@]+:[^\s@]+@(?!localhost\b|127\.0\.0\.1\b)"
    ),
    # A named secret with a value typed in, as in KEY=value or KEY: value.
    # Values starting with $, < or { are placeholders such as ${{ secrets.X }}.
    "Filled-in secret setting": re.compile(
        r"^\s*(?:export\s+)?(?:DATABASE_URL\w*|\w+_API_KEY|\w+_SECRET(?:_KEY)?)"
        r"(?:=|:\s+)[\"']?(?![$<{])[^\s\"']{8,}"
    ),
}


class Finding(NamedTuple):
    path: str
    line: int
    kind: str


def git(root: Path, *arguments: str) -> bytes:
    command = ["git", *arguments]
    return subprocess.run(command, cwd=root, capture_output=True, check=True).stdout  # noqa: S603


def git_file_names(root: Path, *arguments: str) -> set[str]:
    return {name for name in git(root, *arguments, "-z").decode("utf-8").split("\0") if name}


def scan_text(path: str, text: str) -> list[Finding]:
    return [
        Finding(path, number, kind)
        for number, line in enumerate(text.splitlines(), start=1)
        for kind, pattern in PATTERNS.items()
        if pattern.search(line)
    ]


def scan(root: Path) -> list[Finding]:
    # Tracked files plus new files that are not ignored.
    names = git_file_names(root, "ls-files", "--cached", "--others", "--exclude-standard")
    # Files edited after `git add`: Git would commit the older, staged version.
    edited_after_staging = git_file_names(root, "diff", "--name-only")

    findings: set[Finding] = set()
    for name in names:
        file = root / name
        if file.name.startswith(".env") and file.name != ".env.example":
            findings.add(Finding(name, 0, "Environment file must not be in Git"))
        versions = [file.read_bytes()] if file.is_file() else []
        if name in edited_after_staging:
            versions.append(git(root, "show", f":{name}"))
        for data in versions:
            if b"\0" not in data[:8192]:  # skip images and other binary files
                findings.update(scan_text(name, data.decode("utf-8", errors="replace")))
    return sorted(findings)


def main() -> int:
    findings = scan(ROOT)
    for finding in findings:
        print(f"{finding.path}:{finding.line}: {finding.kind}")
    print(f"{len(findings)} possible secret(s) found")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
