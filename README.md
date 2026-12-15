# PR Sentinel

[![CI](https://github.com/kkisdevil/pr-sentinel/actions/workflows/ci.yml/badge.svg)](https://github.com/kkisdevil/pr-sentinel/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

PR Sentinel is a deterministic, offline-first GitHub Action and Python CLI that helps maintainers review pull requests. It summarizes unified Git diffs, flags common review risks, suggests labels, and drafts release notes without sending code to a network service by default.

## Features

- Parses unified Git diffs, including renames, binary files, mode changes, and quoted paths.
- Flags possible secrets, oversized changes, missing tests, dependency changes, risky paths, binary files, and documentation-only changes.
- Produces deterministic Markdown or JSON reports.
- Suggests pull request labels from the changed files and findings.
- Drafts release notes from the changed files and findings.
- Runs fully offline with Python's standard library.
- Optionally requests an OpenAI-compatible summary when `OPENAI_API_KEY` is provided.
- Never prints matched secret values in findings.

## Quick start

Run PR Sentinel against a saved diff:

```bash
python -m pr_sentinel.cli --diff-file examples/sample.diff
```

Run it against a Git range:

```bash
python -m pr_sentinel.cli --git-range origin/main...HEAD
```

Write JSON instead of Markdown:

```bash
python -m pr_sentinel.cli --diff-file examples/sample.diff --format json
```

Write the report to a file:

```bash
python -m pr_sentinel.cli --diff-file examples/sample.diff --output pr-sentinel-report.md
```

## GitHub Action

Add PR Sentinel to a pull request workflow:

```yaml
name: PR Sentinel

on:
  pull_request:

permissions:
  contents: read
  pull-requests: write

jobs:
  pr-sentinel:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - uses: kkisdevil/pr-sentinel@v1
        with:
          fail-on-findings: "true"
```

The action writes the report to the GitHub step summary and posts or updates a pull request comment when the workflow has `pull-requests: write` permission.

## Optional AI summaries

PR Sentinel works without an API key. If `OPENAI_API_KEY` is available and `--ai` is passed to the CLI, PR Sentinel sends a redacted diff summary to an OpenAI-compatible chat completions endpoint and appends the returned summary to the report.

```bash
OPENAI_API_KEY=... python -m pr_sentinel.cli --diff-file examples/sample.diff --ai
```

You can override the endpoint and model:

```bash
OPENAI_BASE_URL=https://api.openai.com/v1 \
OPENAI_MODEL=gpt-4o-mini \
python -m pr_sentinel.cli --diff-file examples/sample.diff --ai
```

Secret-like values are redacted before the prompt is built. If the request fails, PR Sentinel still produces the deterministic report.

## Exit codes

| Code | Meaning |
| ---: | --- |
| 0 | Analysis completed and no findings were reported. |
| 1 | Analysis completed and one or more findings were reported. |
| 2 | Usage or file I/O error. |
| 3 | The diff could not be parsed. |
| 4 | Git could not produce the requested diff. |

## Rules

| Rule | Severity | What it checks |
| --- | --- | --- |
| `possible-secret` | High or Critical | Added lines matching secret patterns or high-entropy tokens. |
| `large-diff` | Medium or High | Total changed lines or file count above configured thresholds. |
| `large-file-change` | Medium or High | A single file with many changed lines. |
| `missing-tests` | Medium | Source files changed without test files. |
| `dependency-change` | Medium | Dependency manifests or lockfiles changed. |
| `risky-path` | Medium, High, or Critical | Credential, workflow, infrastructure, or release-sensitive paths. |
| `binary-file` | Medium | Binary files that need manual review. |
| `documentation-only` | Low | Documentation files that usually need a lighter review. |

## Development

Install the development tools and run the test suite:

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check .
python -m mypy src tests
```

## Example

See [`examples/sample.diff`](examples/sample.diff) and the generated [`examples/sample-report.md`](examples/sample-report.md).

## License

MIT. See [LICENSE](LICENSE).

See [examples/sample-report.md](examples/sample-report.md) for a full sample report generated from [examples/sample.diff](examples/sample.diff).

PR Sentinel reviews its own pull requests with the bundled workflow; see the report comment on this repository's pull requests for a live example.
