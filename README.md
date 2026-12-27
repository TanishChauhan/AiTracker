# AI news tracker

Tracks the good and bad sides of AI news, with a source link for every story.

**Status:** early build. The repository and its safety checks are in place. There is no
news pipeline or website yet.

## Setup
You need Python 3.11 or newer and Git.

```
python -m pip install --user uv
python -m uv sync
git config core.hooksPath .githooks
python -m uv run python scripts/check.py
```

The last command runs the code rules, formatting, type, test, secret and vulnerability
checks. The same checks run on GitHub after every push.

## Secrets
Copy `.env.example` to `.env` and fill in the values there. Git ignores `.env`. No keys
are needed yet.
