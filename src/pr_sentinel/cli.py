"""Command-line interface for PR Sentinel."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from pr_sentinel import __version__
from pr_sentinel.ai import summarize_with_ai
from pr_sentinel.diff import DiffParseError, parse_diff
from pr_sentinel.report import build_report, render_json, render_markdown
from pr_sentinel.rules import evaluate

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2
EXIT_PARSE = 3
EXIT_GIT = 4


class GitError(RuntimeError):
    """Raised when Git cannot produce a requested diff."""


def main(argv: list[str] | None = None) -> int:
    """Run the PR Sentinel command-line interface."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        diff_text = _read_diff_text(args)
        diff = parse_diff(diff_text)
        findings = evaluate(diff)

        ai_summary: str | None = None
        if args.ai:
            ai_result = summarize_with_ai(
                diff,
                findings,
                base_url=args.base_url,
                model=args.model,
                timeout=args.timeout,
            )
            ai_summary = ai_result.text
            if ai_result.error:
                print(f"warning: {ai_result.error}", file=sys.stderr)

        report = build_report(diff, findings, ai_summary=ai_summary)
        output = render_json(report) if args.format == "json" else render_markdown(report)
        _write_output(output, args.output)
    except DiffParseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_PARSE
    except GitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_GIT
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    return EXIT_FINDINGS if findings else EXIT_OK


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-sentinel",
        description=(
            "Analyze a unified Git diff and produce a maintainer review report."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--diff-file",
        metavar="PATH",
        help="Path to a unified diff file, or '-' for stdin.",
    )
    source.add_argument(
        "--git-range",
        metavar="RANGE",
        help="Git revision range, such as origin/main...HEAD.",
    )

    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--output",
        metavar="PATH",
        help="Write output to PATH instead of stdout.",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        help=(
            "Request an optional OpenAI-compatible summary when "
            "OPENAI_API_KEY is set."
        ),
    )
    parser.add_argument(
        "--base-url",
        help="OpenAI-compatible API base URL.",
    )
    parser.add_argument(
        "--model",
        help="OpenAI-compatible model name.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="AI request timeout in seconds (default: 30).",
    )

    return parser


def _read_diff_text(args: argparse.Namespace) -> str:
    if args.diff_file:
        if args.diff_file == "-":
            return sys.stdin.read()
        return Path(args.diff_file).read_text(encoding="utf-8")

    if args.git_range:
        return _read_git_range(args.git_range)

    raise AssertionError("argparse requires a diff source")


def _read_git_range(git_range: str) -> str:
    if not git_range.strip():
        raise GitError("Git range must not be empty.")

    command = ["git", "diff", "--no-ext-diff", "--find-renames", git_range]
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise GitError(f"could not run git: {exc}") from exc

    if completed.returncode != 0:
        message = completed.stderr.strip() or "git diff failed"
        raise GitError(message)

    return completed.stdout


def _write_output(output: str, output_path: str | None) -> None:
    if output_path:
        Path(output_path).write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)


if __name__ == "__main__":
    raise SystemExit(main())
