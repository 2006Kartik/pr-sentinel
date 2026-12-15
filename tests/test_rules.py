"""Tests for deterministic heuristic risk rules."""

from __future__ import annotations

import pytest

from pr_sentinel.diff import Diff, parse_diff
from pr_sentinel.rules import (
    RuleConfig,
    Severity,
    evaluate,
    highest_severity,
    is_dependency_path,
    is_documentation_path,
    is_risky_path,
    is_source_path,
    is_test_path,
)


def added_file(path: str, *lines: str) -> str:
    """Construct an added-file unified diff."""
    body = "\n".join(f"+{line}" for line in lines)
    return f"""diff --git a/{path} b/{path}
new file mode 100644
index 0000000..1111111
--- /dev/null
+++ b/{path}
@@ -0,0 +1,{len(lines)} @@
{body}
"""


def modified_file(path: str, old: str, new: str) -> str:
    """Construct a one-line modified-file unified diff."""
    return f"""diff --git a/{path} b/{path}
index 1111111..2222222 100644
--- a/{path}
+++ b/{path}
@@ -1 +1 @@
-{old}
+{new}
"""


def rule_ids(diff: Diff) -> set[str]:
    """Return the set of rule IDs produced for a diff."""
    return {finding.rule_id for finding in evaluate(diff)}


def test_empty_diff_has_no_findings() -> None:
    diff = parse_diff("")

    assert evaluate(diff) == ()
    assert highest_severity(evaluate(diff)) is Severity.INFO


def test_possible_secret_finding_does_not_include_secret_value() -> None:
    diff = parse_diff(
        modified_file(
            "src/pr_sentinel/config.py",
            'API_KEY = "old-value"',
            'API_KEY = "sk-test-1234567890abcdef"',
        )
    )

    findings = evaluate(diff)
    secret_findings = [
        finding for finding in findings if finding.rule_id == "possible-secret"
    ]

    assert len(secret_findings) == 1
    assert secret_findings[0].severity is Severity.CRITICAL
    assert secret_findings[0].line == 1
    assert "sk-test-1234567890abcdef" not in secret_findings[0].message
    assert "sk-test-1234567890abcdef" not in secret_findings[0].recommendation


def test_placeholder_secret_is_not_flagged() -> None:
    diff = parse_diff(
        modified_file(
            "src/pr_sentinel/config.py",
            'API_KEY = "old-value"',
            'API_KEY = "changeme"',
        )
    )

    assert "possible-secret" not in rule_ids(diff)


def test_high_entropy_token_is_flagged_as_high() -> None:
    diff = parse_diff(
        added_file(
            "src/pr_sentinel/tokens.py",
            'TOKEN = "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC4"',
        )
    )

    findings = evaluate(diff)
    secret_findings = [
        finding for finding in findings if finding.rule_id == "possible-secret"
    ]

    assert secret_findings
    assert secret_findings[0].severity in {Severity.HIGH, Severity.CRITICAL}


def test_missing_tests_when_source_changes_without_tests() -> None:
    diff = parse_diff(modified_file("src/pr_sentinel/example.py", "x = 1", "x = 2"))

    assert "missing-tests" in rule_ids(diff)


def test_missing_tests_not_flagged_when_tests_change() -> None:
    diff = parse_diff(
        modified_file("src/pr_sentinel/example.py", "x = 1", "x = 2")
        + modified_file("tests/test_example.py", "assert x == 1", "assert x == 2")
    )

    assert "missing-tests" not in rule_ids(diff)


def test_dependency_and_documentation_rules() -> None:
    diff = parse_diff(
        modified_file("pyproject.toml", "dependencies = []", 'dependencies = ["pytest"]')
        + modified_file("README.md", "Old title", "New title")
    )

    ids = rule_ids(diff)
    assert "dependency-change" in ids
    assert "documentation-only" in ids


def test_risky_path_and_binary_rules() -> None:
    diff = parse_diff(
        modified_file(
            ".github/workflows/ci.yml",
            "run: echo old",
            "run: echo new",
        )
        + """diff --git a/assets/logo.png b/assets/logo.png
index 1111111..2222222 100644
Binary files a/assets/logo.png and b/assets/logo.png differ
"""
    )

    ids = rule_ids(diff)
    assert "risky-path" in ids
    assert "binary-file" in ids


def test_large_diff_and_large_file_rules() -> None:
    lines = tuple(f"value_{index} = {index}" for index in range(20))
    diff = parse_diff(added_file("src/pr_sentinel/generated.py", *lines))
    config = RuleConfig(large_diff_lines=10, large_file_lines=10)

    ids = {finding.rule_id for finding in evaluate(diff, config)}
    assert "large-diff" in ids
    assert "large-file-change" in ids


def test_shell_pipe_rule() -> None:
    diff = parse_diff(
        added_file(
            "scripts/install.sh",
            "curl https://example.com/install.sh | sh",
        )
    )

    assert "risky-shell-pipe" in rule_ids(diff)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_rules.py", True),
        ("src/pr_sentinel/test_rules.py", True),
        ("src/pr_sentinel/rules.py", False),
        ("frontend/app.test.ts", True),
        ("frontend/app.ts", False),
    ],
)
def test_is_test_path(path: str, expected: bool) -> None:
    assert is_test_path(path) is expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/pr_sentinel/rules.py", True),
        ("tests/test_rules.py", False),
        ("README.md", False),
        ("frontend/app.tsx", True),
    ],
)
def test_is_source_path(path: str, expected: bool) -> None:
    assert is_source_path(path) is expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("pyproject.toml", True),
        ("requirements/base.txt", True),
        ("package-lock.json", True),
        ("src/pr_sentinel/rules.py", False),
    ],
)
def test_is_dependency_path(path: str, expected: bool) -> None:
    assert is_dependency_path(path) is expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("README.md", True),
        ("docs/guide.rst", True),
        ("src/pr_sentinel/rules.py", False),
    ],
)
def test_is_documentation_path(path: str, expected: bool) -> None:
    assert is_documentation_path(path) is expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (".github/workflows/ci.yml", True),
        ("src/pr_sentinel/config.py", True),
        ("deploy/prod.tf", True),
        ("src/pr_sentinel/rules.py", False),
    ],
)
def test_is_risky_path(path: str, expected: bool) -> None:
    assert is_risky_path(path) is expected


def test_findings_are_deterministically_sorted() -> None:
    diff = parse_diff(
        modified_file("README.md", "Old", "New")
        + modified_file(
            "src/pr_sentinel/config.py",
            'API_KEY = "old-value"',
            'API_KEY = "sk-test-1234567890abcdef"',
        )
    )

    findings = evaluate(diff)

    assert findings[0].rule_id == "possible-secret"
    assert findings == evaluate(diff)
