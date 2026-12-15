"""Optional OpenAI-compatible summaries with offline fallback."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from pr_sentinel.diff import Diff, LineKind
from pr_sentinel.rules import SECRET_PATTERNS, Finding

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TIMEOUT_SECONDS = 30.0
MAX_PROMPT_CHARS = 12000


class _ResponseLike(Protocol):
    """Minimal response interface used by the AI summary request."""

    def __enter__(self) -> _ResponseLike:
        """Enter the response context."""

    def __exit__(self, *args: object) -> None:
        """Exit the response context."""

    def read(self) -> bytes:
        """Read the response body."""


class _Opener(Protocol):
    """Callable that opens an HTTP request and returns a response."""

    def __call__(
        self, request: urllib.request.Request, *, timeout: float
    ) -> _ResponseLike:
        """Open ``request`` with the given timeout."""


@dataclass(frozen=True)
class AISummaryResult:
    """Result of an optional AI summary attempt."""

    text: str | None
    used_ai: bool
    error: str | None = None


def summarize_with_ai(
    diff: Diff,
    findings: tuple[Finding, ...],
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    opener: _Opener | None = None,
) -> AISummaryResult:
    """Request an AI summary, returning a graceful fallback result on failure."""
    key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY")
    if api_key is not None and api_key == "":
        return AISummaryResult(
            text=None,
            used_ai=False,
            error="AI summary is disabled.",
        )
    if not key:
        return AISummaryResult(
            text=None,
            used_ai=False,
            error="OPENAI_API_KEY is not set.",
        )

    endpoint_base = (
        base_url or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL
    ).rstrip("/")
    selected_model = model or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
    prompt = _build_prompt(diff, findings)

    payload = {
        "model": selected_model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You summarize pull-request diffs for open-source maintainers. "
                    "Be concise, factual, and never repeat secret values."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
    }

    request = urllib.request.Request(
        f"{endpoint_base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        if opener is None:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
        else:
            with opener(request, timeout=timeout) as response:
                raw = response.read()
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        return AISummaryResult(
            text=None,
            used_ai=False,
            error=f"AI summary request failed: {exc}",
        )

    try:
        data = json.loads(raw.decode("utf-8"))
        text = _extract_message_text(data)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return AISummaryResult(
            text=None,
            used_ai=False,
            error=f"AI summary response was invalid: {exc}",
        )

    if not text:
        return AISummaryResult(
            text=None,
            used_ai=False,
            error="AI summary response did not contain text.",
        )

    return AISummaryResult(text=text, used_ai=True)


def _build_prompt(diff: Diff, findings: tuple[Finding, ...]) -> str:
    lines = [
        "Summarize this pull request for a maintainer.",
        "",
        f"Files changed: {len(diff.files)}",
        f"Additions: {diff.additions}",
        f"Deletions: {diff.deletions}",
        "",
        "Files:",
    ]

    for file_diff in diff.files:
        lines.append(
            f"- {file_diff.path} ({file_diff.status.value}, "
            f"+{file_diff.additions}/-{file_diff.deletions})"
        )

    lines.extend(["", "Findings:"])
    if findings:
        for finding in findings:
            location = finding.path or "repository"
            if finding.line is not None:
                location = f"{location}:{finding.line}"
            lines.append(
                f"- [{finding.severity.value}] {finding.rule_id} "
                f"at {location}: {finding.title}"
            )
    else:
        lines.append("- None")

    lines.extend(["", "Changed lines (secret-like values are redacted):"])
    for file_diff in diff.files:
        for line in file_diff.all_lines:
            if line.kind is LineKind.CONTEXT:
                continue
            prefix = "+" if line.kind is LineKind.ADDED else "-"
            lines.append(f"{prefix}{_redact_secret_like(line.content)}")

    prompt = "\n".join(lines)
    if len(prompt) > MAX_PROMPT_CHARS:
        prompt = prompt[:MAX_PROMPT_CHARS].rstrip() + "\n[truncated]"
    return prompt


def _extract_message_text(data: Any) -> str:
    if not isinstance(data, dict):
        raise ValueError("response JSON is not an object")

    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("response JSON has no choices")

    first = choices[0]
    if not isinstance(first, dict):
        raise ValueError("response choice is not an object")

    message = first.get("message")
    if not isinstance(message, dict):
        raise ValueError("response choice has no message")

    content = message.get("content")
    if not isinstance(content, str):
        raise ValueError("response message content is not text")

    return content.strip()


def _redact_secret_like(value: str) -> str:
    redacted = value
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted
