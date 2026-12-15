# Changelog

All notable changes to PR Sentinel will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-15

### Added

- Initial public release of PR Sentinel.
- Unified Git diff parser with support for added, deleted, modified, renamed, binary, mode-change, and quoted-path diffs.
- Deterministic risk rules for possible secrets, high-entropy tokens, large diffs, large file changes, missing tests, dependency changes, risky paths, binary files, documentation-only changes, and remote shell pipes.
- Markdown and JSON report renderers with risk scores, findings, suggested labels, changed-file tables, and release-note drafts.
- Python CLI with `--diff-file`, `--git-range`, `--format`, `--output`, `--version`, and documented exit codes.
- Optional OpenAI-compatible AI summaries with secret redaction and graceful offline fallback.
- Composite GitHub Action that writes a step summary, posts or updates a PR comment, exposes outputs, and can fail on findings.
- Example diff and generated sample report.
- Pytest test suite covering parsing, rules, reports, CLI behavior, Git errors, and offline AI fallback.
- CI workflow for Python 3.11, 3.12, and 3.13.
- Dogfood PR Sentinel workflow for this repository.

### Security

- Secret findings never include matched secret values.
- AI prompts redact secret-like values before any optional network request.
- Core analysis runs offline with the Python standard library.
