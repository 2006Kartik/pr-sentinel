"""Render deterministic PR Sentinel reports and release-note drafts."""

from __future__ import annotations

import json
from dataclasses import dataclass

from pr_sentinel import __version__
from pr_sentinel.diff import Diff, FileDiff
from pr_sentinel.rules import (
    Finding,
    Severity,
    highest_severity,
    is_dependency_path,
    is_documentation_path,
    is_risky_path,
    is_test_path,
)

_SEVERITY_WEIGHTS: dict[Severity, float] = {
    Severity.INFO: 0.2,
    Severity.LOW: 0.8,
    Severity.MEDIUM: 1.8,
    Severity.HIGH: 3.5,
    Severity.CRITICAL: 5.0,
}


@dataclass(frozen=True)
class ReportData:
    """Structured report data used by Markdown and JSON renderers."""

    version: str
    files_changed: int
    additions: int
    deletions: int
    changed_lines: int
    risk_score: float
    highest_severity: Severity
    summary: str
    findings: tuple[Finding, ...]
    suggested_labels: tuple[str, ...]
    release_notes: str
    ai_summary: str | None
    files: tuple[FileDiff, ...]


def build_report(
    diff: Diff,
    findings: tuple[Finding, ...],
    *,
    version: str = __version__,
    ai_summary: str | None = None,
) -> ReportData:
    """Build structured report data from a diff and findings."""
    risk_score = compute_risk_score(findings)
    summary = _build_summary(diff, findings, risk_score)
    labels = suggest_labels(diff, findings)
    release_notes = build_release_notes(diff, findings)

    return ReportData(
        version=version,
        files_changed=len(diff.files),
        additions=diff.additions,
        deletions=diff.deletions,
        changed_lines=diff.changed_lines,
        risk_score=risk_score,
        highest_severity=highest_severity(findings),
        summary=summary,
        findings=findings,
        suggested_labels=labels,
        release_notes=release_notes,
        ai_summary=ai_summary,
        files=diff.files,
    )


def compute_risk_score(findings: tuple[Finding, ...]) -> float:
    """Compute a deterministic 0–10 risk score from findings."""
    if not findings:
        return 0.0

    score = sum(_SEVERITY_WEIGHTS[finding.severity] for finding in findings)
    score += min(len(findings), 10) * 0.1
    return round(min(score, 10.0), 2)


def suggest_labels(diff: Diff, findings: tuple[Finding, ...]) -> tuple[str, ...]:
    """Suggest deterministic labels for a pull request."""
    labels: set[str] = set()

    if any(is_test_path(file_diff.path) for file_diff in diff.files):
        labels.add("tests")
    if any(is_dependency_path(file_diff.path) for file_diff in diff.files):
        labels.add("dependencies")
    if any(is_documentation_path(file_diff.path) for file_diff in diff.files):
        labels.add("documentation")
    if any(is_risky_path(file_diff.path) for file_diff in diff.files):
        labels.add("security-review")
    if diff.changed_lines >= 500:
        labels.add("large-change")

    for finding in findings:
        if finding.rule_id == "possible-secret":
            labels.update({"security-review", "needs-maintainer-review"})
        elif finding.rule_id == "binary-file":
            labels.add("binary-change")
        elif finding.rule_id in {"dependency-change", "dependency-manifest-change"}:
            labels.add("dependencies")
        elif finding.rule_id == "missing-tests":
            labels.add("needs-tests")
        elif finding.rule_id in {"risky-path", "risky-change"}:
            labels.add("security-review")
        elif finding.rule_id == "large-diff":
            labels.add("large-change")

    if not labels:
        labels.add("needs-review")

    return tuple(sorted(labels))


def build_release_notes(diff: Diff, findings: tuple[Finding, ...]) -> str:
    """Build a deterministic release-note draft."""
    lines = [
        "### Summary",
        "",
        _release_summary_sentence(diff),
        "",
    ]

    if diff.files:
        lines.extend(["### Changed files", ""])
        for file_diff in diff.files:
            lines.append(
                f"- `{_escape_markdown(file_diff.path)}` "
                f"({file_diff.status.value}, "
                f"+{file_diff.additions}/-{file_diff.deletions})"
            )
    else:
        lines.extend(["### Changed files", "", "- No file changes detected."])

    lines.extend(["", "### Review notes", ""])
    if findings:
        for finding in findings:
            lines.append(
                f"- **{_escape_markdown(finding.severity.value.title())}:** "
                f"{_escape_markdown(finding.title)}"
            )
    else:
        lines.append("- No deterministic risk findings were reported.")

    return "\n".join(lines)


def render_markdown(report: ReportData) -> str:
    """Render a report as deterministic Markdown."""
    lines: list[str] = [
        "# PR Sentinel Report",
        "",
        f"**Version:** {_escape_markdown(report.version)}",
        f"**Files changed:** {report.files_changed}",
        f"**Additions:** {report.additions}",
        f"**Deletions:** {report.deletions}",
        f"**Changed lines:** {report.changed_lines}",
        f"**Risk score:** {report.risk_score:.2f} / 10.00",
        f"**Highest severity:** {_escape_markdown(report.highest_severity.value)}",
        "",
        "## Summary",
        "",
        _escape_markdown(report.summary),
        "",
        "## Findings",
        "",
    ]

    if report.findings:
        for finding in report.findings:
            lines.extend(
                [
                    f"### {_escape_markdown(finding.severity.value.upper())}: "
                    f"{_escape_markdown(finding.title)}",
                    "",
                    f"- **Rule:** `{_escape_markdown(finding.rule_id)}`",
                    f"- **Location:** `{_escape_markdown(_format_location(finding))}`",
                    f"- **Message:** {_escape_markdown(finding.message)}",
                    f"- **Recommendation:** {_escape_markdown(finding.recommendation)}",
                    "",
                ]
            )
    else:
        lines.extend(["No findings.", "", ""])

    lines.extend(["## Suggested labels", "", ""])
    if report.suggested_labels:
        lines.extend(
            f"- `{_escape_markdown(label)}`" for label in report.suggested_labels
        )
    else:
        lines.append("- None")

    lines.extend(
        [
            "",
            "## Changed files",
            "",
            "| File | Status | Additions | Deletions | Binary |",
            "| --- | --- | ---: | ---: | --- |",
        ]
    )

    if report.files:
        for file_diff in report.files:
            lines.append(
                f"| `{_escape_markdown(file_diff.path)}` "
                f"| {_escape_markdown(file_diff.status.value)} "
                f"| {file_diff.additions} "
                f"| {file_diff.deletions} "
                f"| {'yes' if file_diff.is_binary else 'no'} |"
            )
    else:
        lines.append("| _No files_ |  | 0 | 0 | no |")

    lines.extend(["", "## Release notes draft", "", report.release_notes])

    if report.ai_summary:
        lines.extend(["", "## AI summary", "", _escape_markdown(report.ai_summary)])

    lines.extend(
        [
            "",
            "## Safety note",
            "",
            "Secret findings are heuristic signals. Verify credentials out of band, "
            "rotate exposed secrets, and never paste secret values into issues or "
            "pull requests.",
        ]
    )

    return "\n".join(lines).rstrip() + "\n"


def render_json(report: ReportData) -> str:
    """Render a report as deterministic JSON."""
    payload = {
        "version": report.version,
        "files_changed": report.files_changed,
        "additions": report.additions,
        "deletions": report.deletions,
        "changed_lines": report.changed_lines,
        "risk_score": report.risk_score,
        "highest_severity": report.highest_severity.value,
        "summary": report.summary,
        "findings": [
            {
                "rule_id": finding.rule_id,
                "severity": finding.severity.value,
                "title": finding.title,
                "message": finding.message,
                "recommendation": finding.recommendation,
                "path": finding.path,
                "line": finding.line,
                "score": finding.score,
            }
            for finding in report.findings
        ],
        "suggested_labels": list(report.suggested_labels),
        "release_notes": report.release_notes,
        "ai_summary": report.ai_summary,
        "files": [
            {
                "path": file_diff.path,
                "old_path": file_diff.old_path,
                "new_path": file_diff.new_path,
                "status": file_diff.status.value,
                "additions": file_diff.additions,
                "deletions": file_diff.deletions,
                "changed_lines": file_diff.changed_lines,
                "is_binary": file_diff.is_binary,
            }
            for file_diff in report.files
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _build_summary(
    diff: Diff,
    findings: tuple[Finding, ...],
    risk_score: float,
) -> str:
    if not diff.files:
        return "No file changes were detected in the supplied diff."

    parts = [
        f"This change modifies {len(diff.files)} file(s) with "
        f"{diff.additions} addition(s) and {diff.deletions} deletion(s)."
    ]

    if findings:
        parts.append(
            f"PR Sentinel found {len(findings)} deterministic finding(s); "
            f"the highest severity is {highest_severity(findings).value} "
            f"and the risk score is {risk_score:.2f} out of 10.00."
        )
    else:
        parts.append("PR Sentinel found no deterministic risk findings.")

    return " ".join(parts)


def _release_summary_sentence(diff: Diff) -> str:
    if not diff.files:
        return "No file changes were detected."

    paths = ", ".join(
        f"`{_escape_markdown(file_diff.path)}`" for file_diff in diff.files[:5]
    )
    suffix = "" if len(diff.files) <= 5 else f", and {len(diff.files) - 5} more"
    return f"This change updates {len(diff.files)} file(s): {paths}{suffix}."


def _format_location(finding: Finding) -> str:
    if finding.path is None:
        return "repository"
    if finding.line is None:
        return finding.path
    return f"{finding.path}:{finding.line}"


def _escape_markdown(value: str) -> str:
    escaped = value.replace("\\", "\\\\")
    for char in "`*_[]()#+-.!|<>":
        escaped = escaped.replace(char, f"\\{char}")
    return escaped.replace("\n", " ")
