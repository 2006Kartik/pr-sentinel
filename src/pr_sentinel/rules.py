"""Deterministic heuristic risk rules for parsed pull request diffs."""

from __future__ import annotations

import fnmatch
import math
import re
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath

from pr_sentinel.diff import Diff, LineKind


class Severity(Enum):
    """Severity levels used by PR Sentinel findings."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True)
class RuleConfig:
    """Thresholds used by deterministic risk rules."""

    large_diff_lines: int = 500
    large_file_lines: int = 300
    max_files: int = 50
    entropy_threshold: float = 4.5
    min_entropy_token_length: int = 20


@dataclass(frozen=True)
class Finding:
    """A single deterministic finding produced by a risk rule."""

    rule_id: str
    severity: Severity
    title: str
    message: str
    recommendation: str
    path: str | None = None
    line: int | None = None
    score: float = 0.0


_RISK_RANK: dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}

SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|secret|password|passwd|pwd)\b"
        r"\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
    ),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(
        r"(?i)\b(?:aws_secret_access_key|azure_client_secret|gcp_service_account_key)\b"
        r"\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
    ),
)

_SECRET_PLACEHOLDERS = frozenset(
    {
        "changeme",
        "example",
        "placeholder",
        "redacted",
        "test",
        "your-api-key",
        "your_api_key",
        "your-token",
        "your_token",
        "<redacted>",
        "<token>",
        "<secret>",
    }
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9+/=_-]{20,}")
_SHELL_PIPE_RE = re.compile(
    r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sh|bash)\b",
    re.IGNORECASE,
)

_DEPENDENCY_FILENAMES = frozenset(
    {
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "requirements-dev.txt",
        "Pipfile",
        "Pipfile.lock",
        "poetry.lock",
        "package.json",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "Cargo.toml",
        "Cargo.lock",
        "go.mod",
        "go.sum",
        "Gemfile",
        "Gemfile.lock",
        "composer.json",
        "composer.lock",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
    }
)

_RISKY_PATH_PATTERNS: tuple[str, ...] = (
    ".github/workflows/**",
    ".github/actions/**",
    "**/.env",
    "**/.env.*",
    "**/*.pem",
    "**/*.key",
    "**/*.p12",
    "**/*.pfx",
    "**/id_rsa",
    "**/id_ed25519",
    "**/credentials*",
    "**/secrets*",
    "**/*secret*",
    "**/*credential*",
    "Dockerfile",
    "**/Dockerfile",
    "docker-compose*.yml",
    "docker-compose*.yaml",
    "**/docker-compose*.yml",
    "**/docker-compose*.yaml",
    "**/*.tf",
    "**/*.tfvars",
    "**/terraform/**",
    "**/k8s/**",
    "**/kubernetes/**",
    "**/helm/**",
    "**/*.sql",
    "**/migrations/**",
    "**/auth/**",
    "**/security/**",
    "**/crypto/**",
    "**/release/**",
    "**/deploy/**",
    "**/deployment/**",
    "action.yml",
    "action.yaml",
    "**/config.py",
    "**/settings.py",
)

_SOURCE_SUFFIXES = frozenset(
    {
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".go",
        ".rs",
        ".java",
        ".kt",
        ".rb",
        ".php",
        ".c",
        ".cc",
        ".cpp",
        ".h",
        ".hpp",
        ".cs",
        ".swift",
        ".scala",
        ".sh",
        ".bash",
        ".zsh",
        ".ps1",
    }
)

_DOC_SUFFIXES = frozenset({".md", ".rst", ".txt", ".adoc"})


def evaluate(diff: Diff, config: RuleConfig | None = None) -> tuple[Finding, ...]:
    """Evaluate all deterministic rules against ``diff``."""
    effective_config = config or RuleConfig()

    findings: list[Finding] = []
    findings.extend(_secret_findings(diff, effective_config))
    findings.extend(_large_diff_findings(diff, effective_config))
    findings.extend(_missing_test_findings(diff))
    findings.extend(_dependency_findings(diff))
    findings.extend(_risky_path_findings(diff))
    findings.extend(_binary_findings(diff))
    findings.extend(_documentation_findings(diff))
    findings.extend(_shell_pipe_findings(diff))

    return tuple(
        sorted(
            findings,
            key=lambda finding: (
                -_RISK_RANK[finding.severity],
                finding.rule_id,
                finding.path or "",
                finding.line or 0,
                finding.title,
            ),
        )
    )


def highest_severity(findings: tuple[Finding, ...]) -> Severity:
    """Return the highest severity in ``findings``."""
    if not findings:
        return Severity.INFO
    return max(
        (finding.severity for finding in findings),
        key=_RISK_RANK.__getitem__,
    )


def is_test_path(path: str) -> bool:
    """Return whether ``path`` looks like a test file."""
    patterns = (
        "tests/**",
        "test/**",
        "**/tests/**",
        "**/test/**",
        "test_*.py",
        "**/test_*.py",
        "*_test.py",
        "**/*_test.py",
        "*.test.js",
        "*.test.ts",
        "*.spec.js",
        "*.spec.ts",
        "**/*.test.js",
        "**/*.test.ts",
        "**/*.spec.js",
        "**/*.spec.ts",
    )
    return _path_matches(path, patterns)


def is_source_path(path: str) -> bool:
    """Return whether ``path`` looks like a source file."""
    return PurePosixPath(path).suffix.lower() in _SOURCE_SUFFIXES and not is_test_path(path)


def is_dependency_path(path: str) -> bool:
    """Return whether ``path`` is a dependency manifest or lockfile."""
    pure_path = PurePosixPath(path)
    return (
        pure_path.name in _DEPENDENCY_FILENAMES
        or path in {"requirements/base.txt", "requirements/prod.txt"}
        or any(
            part in {"requirements", "dependencies"}
            for part in pure_path.parts[:-1]
        )
    )


def is_documentation_path(path: str) -> bool:
    """Return whether ``path`` is documentation."""
    pure_path = PurePosixPath(path)
    return (
        pure_path.suffix.lower() in _DOC_SUFFIXES
        or pure_path.name.lower()
        in {"readme", "changelog", "contributing", "security", "license", "notice"}
        or path.startswith("docs/")
    )


def is_risky_path(path: str) -> bool:
    """Return whether ``path`` is commonly review-sensitive."""
    return _path_matches(path, _RISKY_PATH_PATTERNS) or PurePosixPath(path).name in {
        ".env",
        ".env.local",
        ".env.production",
        "id_rsa",
        "id_ed25519",
    }


def _secret_findings(diff: Diff, config: RuleConfig) -> list[Finding]:
    findings: list[Finding] = []

    for file_diff in diff.files:
        for line in file_diff.all_lines:
            if line.kind is not LineKind.ADDED:
                continue

            secret_match = _find_secret_match(line.content, config)
            if secret_match is None:
                continue

            severity = Severity.CRITICAL if secret_match else Severity.HIGH
            score = 9.0 if secret_match else 7.0
            findings.append(
                _make_finding(
                    rule_id="possible-secret",
                    severity=severity,
                    title="Possible secret detected in added lines.",
                    message=(
                        "Added lines match a secret-like pattern. Treat this as a "
                        "heuristic signal and verify before merging."
                    ),
                    recommendation=(
                        "Remove the credential from the diff, rotate it if it was ever "
                        "committed, and load secrets from the environment or a secret "
                        "manager."
                    ),
                    path=file_diff.path,
                    line=line.new_lineno,
                    score=score,
                )
            )

    return findings


def _find_secret_match(content: str, config: RuleConfig) -> bool | None:
    for pattern in SECRET_PATTERNS:
        match = pattern.search(content)
        if match is None:
            continue

        groups = [group for group in match.groups() if group]
        if groups and all(_is_placeholder_secret(group) for group in groups):
            continue

        return True

    for token in _TOKEN_RE.findall(content):
        if _is_probable_high_entropy_token(token, config):
            return False

    return None


def _is_placeholder_secret(value: str) -> bool:
    normalized = value.strip().strip("\"'").lower()
    return (
        normalized in _SECRET_PLACEHOLDERS
        or normalized.startswith("<")
        or normalized.startswith("${")
    )


def _is_probable_high_entropy_token(token: str, config: RuleConfig) -> bool:
    if len(token) < config.min_entropy_token_length:
        return False
    if not any(char.isalpha() for char in token):
        return False
    if not any(char.isdigit() for char in token):
        return False
    return _entropy(token) >= config.entropy_threshold


def _entropy(value: str) -> float:
    counts = Counter(value)
    length = len(value)
    return -sum(
        (count / length) * math.log2(count / length)
        for count in counts.values()
    )


def _large_diff_findings(diff: Diff, config: RuleConfig) -> list[Finding]:
    findings: list[Finding] = []

    if diff.changed_lines >= config.large_diff_lines or len(diff.files) > config.max_files:
        score = 6.0
        if diff.changed_lines >= config.large_diff_lines * 2:
            score = 8.0
        findings.append(
            _make_finding(
                rule_id="large-diff",
                severity=_severity_for_score(score),
                title="Large pull request diff.",
                message=(
                    f"This change touches {len(diff.files)} file(s) and "
                    f"{diff.changed_lines} changed line(s), which can make review "
                    "less reliable."
                ),
                recommendation=(
                    "Split the change into smaller pull requests or explain why the "
                    "large scope is necessary."
                ),
                score=score,
            )
        )

    for file_diff in diff.files:
        if file_diff.changed_lines < config.large_file_lines:
            continue

        score = 5.0
        if file_diff.changed_lines >= config.large_file_lines * 2:
            score = 7.0
        findings.append(
            _make_finding(
                rule_id="large-file-change",
                severity=_severity_for_score(score),
                title="Large change in a single file.",
                message=(
                    f"{file_diff.path} changes {file_diff.changed_lines} line(s), "
                    "which deserves focused review."
                ),
                recommendation=(
                    "Review this file separately and consider splitting unrelated "
                    "changes."
                ),
                path=file_diff.path,
                score=score,
            )
        )

    return findings


def _missing_test_findings(diff: Diff) -> list[Finding]:
    source_files = [
        file_diff for file_diff in diff.files if is_source_path(file_diff.path)
    ]
    test_files = [
        file_diff for file_diff in diff.files if is_test_path(file_diff.path)
    ]

    if not source_files or test_files:
        return []

    return [
        _make_finding(
            rule_id="missing-tests",
            severity=Severity.MEDIUM,
            title="Missing test changes.",
            message="Source files changed without any test file changes.",
            recommendation=(
                "Add or update tests for the changed behavior, or document why "
                "existing tests already cover it."
            ),
            score=4.0,
        )
    ]


def _dependency_findings(diff: Diff) -> list[Finding]:
    findings: list[Finding] = []

    for file_diff in diff.files:
        if not is_dependency_path(file_diff.path):
            continue

        findings.append(
            _make_finding(
                rule_id="dependency-change",
                severity=Severity.MEDIUM,
                title="Dependency manifest changed.",
                message=(
                    "Dependency manifests can change install behavior, transitive "
                    "packages, and supply-chain risk."
                ),
                recommendation=(
                    "Review dependency names, versions, sources, and lockfile "
                    "changes carefully."
                ),
                path=file_diff.path,
                score=4.0,
            )
        )

    return findings


def _risky_path_findings(diff: Diff) -> list[Finding]:
    findings: list[Finding] = []
    secret_paths = {
        finding.path
        for finding in _secret_findings(diff, RuleConfig())
        if finding.path is not None
    }

    for file_diff in diff.files:
        if not is_risky_path(file_diff.path):
            continue

        score = 3.0
        if file_diff.path in secret_paths:
            score += 4.0
        if is_risky_path(file_diff.path):
            score += 3.0

        findings.append(
            _make_finding(
                rule_id="risky-path",
                severity=_severity_for_score(score),
                title="Risky path changed.",
                message=(
                    "This path is commonly associated with credentials, deployment, "
                    "security, or release risk."
                ),
                recommendation=(
                    "Require maintainer review for this path and verify that no "
                    "secret values are committed."
                ),
                path=file_diff.path,
                score=score,
            )
        )

    return findings


def _binary_findings(diff: Diff) -> list[Finding]:
    findings: list[Finding] = []

    for file_diff in diff.files:
        if not file_diff.is_binary:
            continue

        findings.append(
            _make_finding(
                rule_id="binary-file",
                severity=Severity.MEDIUM,
                title="Binary file changed.",
                message=(
                    "Binary files cannot be reviewed from a text diff and may hide "
                    "unexpected content."
                ),
                recommendation=(
                    "Verify the binary source, checksum, and necessity before merging."
                ),
                path=file_diff.path,
                score=4.0,
            )
        )

    return findings


def _documentation_findings(diff: Diff) -> list[Finding]:
    findings: list[Finding] = []

    for file_diff in diff.files:
        if not is_documentation_path(file_diff.path):
            continue

        findings.append(
            _make_finding(
                rule_id="documentation-only",
                severity=Severity.LOW,
                title="Documentation-only file changed.",
                message=(
                    "This file is documentation and usually needs a lighter review "
                    "path."
                ),
                recommendation="Review for accuracy, links, and user-facing clarity.",
                path=file_diff.path,
                score=1.0,
            )
        )

    return findings


def _shell_pipe_findings(diff: Diff) -> list[Finding]:
    findings: list[Finding] = []

    for file_diff in diff.files:
        for line in file_diff.all_lines:
            if line.kind is not LineKind.ADDED:
                continue
            if not _SHELL_PIPE_RE.search(line.content):
                continue

            findings.append(
                _make_finding(
                    rule_id="risky-shell-pipe",
                    severity=Severity.HIGH,
                    title="Remote shell pipe detected.",
                    message=(
                        "Added lines pipe a downloaded script directly into a shell, "
                        "which is a supply-chain risk."
                    ),
                    recommendation=(
                        "Download, inspect, and pin scripts before execution; avoid "
                        "curl or wget pipes into shells."
                    ),
                    path=file_diff.path,
                    line=line.new_lineno,
                    score=7.0,
                )
            )

    return findings


def _make_finding(
    *,
    rule_id: str,
    severity: Severity,
    title: str,
    message: str,
    recommendation: str,
    path: str | None = None,
    line: int | None = None,
    score: float = 0.0,
) -> Finding:
    return Finding(
        rule_id=rule_id,
        severity=severity,
        title=title,
        message=message,
        recommendation=recommendation,
        path=path,
        line=line,
        score=score,
    )


def _severity_for_score(score: float) -> Severity:
    if score >= 8.0:
        return Severity.CRITICAL
    if score >= 6.0:
        return Severity.HIGH
    if score >= 3.0:
        return Severity.MEDIUM
    return Severity.LOW


def _path_matches(path: str, patterns: tuple[str, ...]) -> bool:
    pure_path = PurePosixPath(path)
    return any(
        pure_path.match(pattern) or fnmatch.fnmatch(path, pattern)
        for pattern in patterns
    )
