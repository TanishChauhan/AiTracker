"""Tests for the safety checks themselves.

Fake secrets are joined together at run time, so this file never contains
anything that looks like a real key.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check import Check, run_check
from scripts.scan_secrets import ROOT, scan, scan_text

FAKE_SECRETS = {
    "Google API key": "AIza" + "x" * 35,
    "Groq API key": "gsk_" + "x" * 40,
    "Anthropic API key": "sk-ant-" + "x" * 40,
    "Langfuse secret key": "sk-lf-" + "a" * 32,
    "GitHub token": "ghp_" + "x" * 36,
    "AWS access key": "AKIA" + "X" * 16,
    "Private key": "-----BEGIN " + "PRIVATE KEY-----",
    "Database password": "postgresql://user:" + "hunter2@db.example.com/news",
    "Filled-in secret setting": "GEMINI_API_KEY" + "=" + "abcdefgh12345678",
}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


@pytest.mark.parametrize(("kind", "secret"), FAKE_SECRETS.items())
def test_each_kind_of_secret_is_found(kind: str, secret: str) -> None:
    assert kind in {finding.kind for finding in scan_text("file.txt", secret)}


@pytest.mark.parametrize(
    "safe_line",
    [
        "GEMINI_API_KEY=",
        "GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}",
        'url = os.environ["DATABASE_URL"]',
        "postgresql://postgres:postgres@localhost:5432/test",
        "Get a Groq key from the console and put it in .env",
    ],
)
def test_safe_lines_are_not_flagged(safe_line: str) -> None:
    assert scan_text("file.txt", safe_line) == []


def test_new_file_with_a_secret_is_found_with_its_line(repo: Path) -> None:
    (repo / "notes.txt").write_text("hello\n" + FAKE_SECRETS["Groq API key"], encoding="utf-8")
    assert [(f.path, f.line) for f in scan(repo)] == [("notes.txt", 2)]


def test_env_file_is_flagged_unless_git_ignores_it(repo: Path) -> None:
    (repo / ".env").write_text("A=1", encoding="utf-8")
    assert [f.path for f in scan(repo)] == [".env"]
    (repo / ".gitignore").write_text(".env\n", encoding="utf-8")
    assert scan(repo) == []


@pytest.mark.parametrize("name", [".env", ".env.local", "web/.env.production"])
def test_this_repo_ignores_env_files(name: str) -> None:
    assert subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT).returncode == 0


def test_env_example_has_names_but_no_values() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    settings = [line for line in lines if line and not line.startswith("#")]
    assert settings
    assert all(line.endswith("=") for line in settings)


def test_runner_reports_pass_fail_and_timeout() -> None:
    def outcome(code: str, timeout: float = 30) -> bool:
        return run_check(Check("x", [sys.executable, "-c", code]), timeout).passed

    assert outcome("pass")
    assert not outcome("raise SystemExit(1)")
    assert not outcome("import time; time.sleep(30)", timeout=0.5)


def test_staged_secret_is_found_even_after_the_file_is_cleaned(repo: Path) -> None:
    file = repo / "notes.txt"
    file.write_text(FAKE_SECRETS["Groq API key"], encoding="utf-8")
    subprocess.run(["git", "add", "notes.txt"], cwd=repo, check=True)
    file.write_text("clean now", encoding="utf-8")
    assert [f.path for f in scan(repo)] == ["notes.txt"]
