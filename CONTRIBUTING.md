# Contributing to PR Sentinel

Thanks for helping improve PR Sentinel. This project aims to be small, deterministic, offline-first, and safe for maintainers to run in CI.

## Development setup

Use Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Running checks

Before opening a pull request, run:

```bash
python -m pytest
python -m ruff check .
python -m mypy src tests
```

## Design principles

- Keep the core CLI standard-library only.
- Prefer deterministic heuristics over network calls.
- Do not print secret values in findings, reports, logs, or test failures.
- Keep report output stable so snapshot tests remain useful.
- Treat AI summaries as optional enrichment, never as a required dependency.
- Add tests for parser edge cases, rules, report rendering, and CLI exit codes.

## Pull request checklist

- The change is focused and explained in the pull request description.
- Tests cover new behavior and important edge cases.
- Documentation is updated when user-facing behavior changes.
- `examples/sample-report.md` is regenerated if report output changes.
- No real credentials, tokens, or private keys are included in code, tests, or examples.
- CI passes on Python 3.11, 3.12, and 3.13.

## Regenerating the sample report

If report rendering changes, regenerate the sample report and update the snapshot expectation in `tests/test_report.py`:

```bash
python -m pr_sentinel.cli --diff-file examples/sample.diff --output examples/sample-report.md || test "$?" -eq 1
```

## Reporting bugs

Please include:

- The PR Sentinel version.
- The Python version.
- A minimal diff that reproduces the issue.
- The command you ran.
- The expected and actual output.

Do not include real secrets in bug reports. Replace credentials with placeholders such as `sk-test-1234567890abcdef` only when the value is clearly fake, or use `<redacted>`.
