"""Report, CLI, Git integration, and offline AI tests."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from pr_sentinel.ai import summarize_with_ai
from pr_sentinel.cli import (
    EXIT_FINDINGS,
    EXIT_GIT,
    EXIT_OK,
    EXIT_PARSE,
    main,
)
from pr_sentinel.diff import parse_diff
from pr_sentinel.report import (
    build_release_notes,
    build_report,
    render_json,
    render_markdown,
    suggest_labels,
)
from pr_sentinel.rules import evaluate

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIFF_PATH = ROOT / "examples" / "sample.diff"
SAMPLE_REPORT_PATH = ROOT / "examples" / "sample-report.md"

EXPECTED_SAMPLE_MARKDOWN = r"""# PR Sentinel Report

**Version:** 1\.0\.0
**Files changed:** 4
**Additions:** 5
**Deletions:** 1
**Changed lines:** 6
**Risk score:** 10.00 / 10.00
**Highest severity:** critical

## Summary

This change modifies 4 file\(s\) with 5 addition\(s\) and 1 deletion\(s\)\. PR Sentinel found 6 deterministic finding\(s\); the highest severity is critical and the risk score is 10\.00 out of 10\.00\.

## Findings

### CRITICAL: Possible secret detected in added lines\.

- **Rule:** `possible\-secret`
- **Location:** `src/pr\_sentinel/config\.py:2`
- **Message:** Added lines match a secret\-like pattern\. Treat this as a heuristic signal and verify before merging\.
- **Recommendation:** Remove the credential from the diff, rotate it if it was ever committed, and load secrets from the environment or a secret manager\.

### CRITICAL: Risky path changed\.

- **Rule:** `risky\-path`
- **Location:** `src/pr\_sentinel/config\.py`
- **Message:** This path is commonly associated with credentials, deployment, security, or release risk\.
- **Recommendation:** Require maintainer review for this path and verify that no secret values are committed\.

### HIGH: Risky path changed\.

- **Rule:** `risky\-path`
- **Location:** `\.github/workflows/ci\.yml`
- **Message:** This path is commonly associated with credentials, deployment, security, or release risk\.
- **Recommendation:** Require maintainer review for this path and verify that no secret values are committed\.

### MEDIUM: Dependency manifest changed\.

- **Rule:** `dependency\-change`
- **Location:** `pyproject\.toml`
- **Message:** Dependency manifests can change install behavior, transitive packages, and supply\-chain risk\.
- **Recommendation:** Review dependency names, versions, sources, and lockfile changes carefully\.

### MEDIUM: Missing test changes\.

- **Rule:** `missing\-tests`
- **Location:** `repository`
- **Message:** Source files changed without any test file changes\.
- **Recommendation:** Add or update tests for the changed behavior, or document why existing tests already cover it\.

### LOW: Documentation\-only file changed\.

- **Rule:** `documentation\-only`
- **Location:** `README\.md`
- **Message:** This file is documentation and usually needs a lighter review path\.
- **Recommendation:** Review for accuracy, links, and user\-facing clarity\.

## Suggested labels


- `dependencies`
- `documentation`
- `needs\-maintainer\-review`
- `needs\-tests`
- `security\-review`

## Changed files

| File | Status | Additions | Deletions | Binary |
| --- | --- | ---: | ---: | --- |
| `src/pr\_sentinel/config\.py` | modified | 1 | 1 | no |
| `pyproject\.toml` | modified | 1 | 0 | no |
| `\.github/workflows/ci\.yml` | modified | 1 | 0 | no |
| `README\.md` | modified | 2 | 0 | no |

## Release notes draft

### Summary

This change updates 4 file(s): `src/pr\_sentinel/config\.py`, `pyproject\.toml`, `\.github/workflows/ci\.yml`, `README\.md`.

### Changed files

- `src/pr\_sentinel/config\.py` (modified, +1/-1)
- `pyproject\.toml` (modified, +1/-0)
- `\.github/workflows/ci\.yml` (modified, +1/-0)
- `README\.md` (modified, +2/-0)

### Review notes

- **Critical:** Possible secret detected in added lines\.
- **Critical:** Risky path changed\.
- **High:** Risky path changed\.
- **Medium:** Dependency manifest changed\.
- **Medium:** Missing test changes\.
- **Low:** Documentation\-only file changed\.

## Safety note

Secret findings are heuristic signals. Verify credentials out of band, rotate exposed secrets, and never paste secret values into issues or pull requests.
"""


def load_sample_diff() -> str:
    """Load the sample diff used by report snapshot tests."""
    return SAMPLE_DIFF_PATH.read_text(encoding="utf-8")


def test_sample_report_snapshot_matches_rendered_output() -> None:
    diff = parse_diff(load_sample_diff())
    report = build_report(diff, evaluate(diff))

    assert render_markdown(report) == EXPECTED_SAMPLE_MARKDOWN
    assert SAMPLE_REPORT_PATH.read_text(encoding="utf-8") == EXPECTED_SAMPLE_MARKDOWN


def test_render_markdown_empty_diff() -> None:
    diff = parse_diff("")
    report = build_report(diff, evaluate(diff))
    markdown = render_markdown(report)

    assert "# PR Sentinel Report" in markdown
    assert "No file changes were detected in the supplied diff\\." in markdown
    assert "No findings." in markdown
    assert report.risk_score == 0.0


def test_render_json_is_deterministic_and_structured() -> None:
    diff = parse_diff(load_sample_diff())
    report = build_report(diff, evaluate(diff))

    payload = json.loads(render_json(report))

    assert payload["version"] == "1.0.0"
    assert payload["files_changed"] == 4
    assert payload["additions"] == 5
    assert payload["deletions"] == 1
    assert payload["highest_severity"] == "critical"
    assert payload["suggested_labels"] == sorted(payload["suggested_labels"])
    assert render_json(report) == render_json(report)


def test_suggest_labels_and_release_notes() -> None:
    diff = parse_diff(load_sample_diff())
    findings = evaluate(diff)

    labels = suggest_labels(diff, findings)
    release_notes = build_release_notes(diff, findings)

    assert "security-review" in labels
    assert "needs-tests" in labels
    assert "dependencies" in labels
    assert "documentation" in labels
    assert "### Summary" in release_notes
    assert "src/pr\\_sentinel/config\\.py" in release_notes


def test_cli_diff_file_markdown_exit_code_and_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main(["--diff-file", str(SAMPLE_DIFF_PATH)])

    captured = capsys.readouterr()
    assert exit_code == EXIT_FINDINGS
    assert "# PR Sentinel Report" in captured.out
    assert captured.err == ""


def test_cli_json_output_file(tmp_path: Path) -> None:
    output_path = tmp_path / "report.json"

    exit_code = main(
        [
            "--diff-file",
            str(SAMPLE_DIFF_PATH),
            "--format",
            "json",
            "--output",
            str(output_path),
        ]
    )

    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert exit_code == EXIT_FINDINGS
    assert payload["files_changed"] == 4


def test_cli_stdin_empty_diff_exit_ok(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    exit_code = main(["--diff-file", "-"])

    captured = capsys.readouterr()
    assert exit_code == EXIT_OK
    assert "No file changes were detected" in captured.out


def test_cli_parse_error_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bad_diff = tmp_path / "bad.diff"
    bad_diff.write_text(
        """diff --git a/example.py b/example.py
--- a/example.py
+++ b/example.py
@@ -1,2 +1,2 @@
 value = 1
""",
        encoding="utf-8",
    )

    exit_code = main(["--diff-file", str(bad_diff)])

    captured = capsys.readouterr()
    assert exit_code == EXIT_PARSE
    assert "error:" in captured.err


def test_cli_git_range_error_exit_code(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=["git", "diff"],
            returncode=128,
            stdout="",
            stderr="fatal: bad revision",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    exit_code = main(["--git-range", "missing...HEAD"])

    captured = capsys.readouterr()
    assert exit_code == EXIT_GIT
    assert "fatal: bad revision" in captured.err


def test_ai_summary_without_key_falls_back_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    diff = parse_diff(load_sample_diff())
    result = summarize_with_ai(diff, evaluate(diff), api_key="")

    assert result.used_ai is False
    assert result.text is None
    assert result.error == "AI summary is disabled."


def test_ai_summary_disabled_with_empty_key() -> None:
    diff = parse_diff(load_sample_diff())
    result = summarize_with_ai(diff, evaluate(diff), api_key="")

    assert result.used_ai is False
    assert result.text is None
    assert result.error == "AI summary is disabled."


def test_ai_summary_uses_injected_opener_without_network() -> None:
    diff = parse_diff(load_sample_diff())
    seen: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": "This PR changes config, CI, docs, and dependencies."
                            }
                        }
                    ]
                }
            ).encode("utf-8")

    def fake_opener(request: object, timeout: float) -> FakeResponse:
        seen["timeout"] = timeout
        return FakeResponse()

    result = summarize_with_ai(
        diff,
        evaluate(diff),
        api_key="test-key",
        opener=fake_opener,
    )

    assert result.used_ai is True
    assert result.text == "This PR changes config, CI, docs, and dependencies."
    assert seen["timeout"] == 30.0


def test_ai_summary_invalid_response_falls_back() -> None:
    diff = parse_diff(load_sample_diff())

    class FakeResponse:
        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return b"not-json"

    def fake_opener(request: object, timeout: float) -> FakeResponse:
        return FakeResponse()

    result = summarize_with_ai(
        diff,
        evaluate(diff),
        api_key="test-key",
        opener=fake_opener,
    )

    assert result.used_ai is False
    assert result.text is None
    assert result.error is not None
    assert "invalid" in result.error
