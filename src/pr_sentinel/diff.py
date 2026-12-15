"""Parse unified Git diffs into typed, immutable data structures."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from enum import Enum


class DiffParseError(ValueError):
    """Raised when a unified diff cannot be parsed safely."""


class LineKind(Enum):
    """The kind of a line inside a diff hunk."""

    CONTEXT = "context"
    ADDED = "added"
    REMOVED = "removed"


class FileStatus(Enum):
    """The status of a file in a diff."""

    ADDED = "added"
    DELETED = "deleted"
    MODIFIED = "modified"
    RENAMED = "renamed"


@dataclass(frozen=True)
class DiffLine:
    """A single parsed line from a diff hunk."""

    kind: LineKind
    content: str
    old_lineno: int | None
    new_lineno: int | None


@dataclass(frozen=True)
class Hunk:
    """A parsed unified-diff hunk."""

    header: str
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: tuple[DiffLine, ...]

    @property
    def additions(self) -> int:
        """Return the number of added lines in this hunk."""
        return sum(1 for line in self.lines if line.kind is LineKind.ADDED)

    @property
    def deletions(self) -> int:
        """Return the number of removed lines in this hunk."""
        return sum(1 for line in self.lines if line.kind is LineKind.REMOVED)


@dataclass(frozen=True)
class FileDiff:
    """A parsed file-level diff."""

    old_path: str | None
    new_path: str | None
    status: FileStatus
    hunks: tuple[Hunk, ...] = ()
    is_binary: bool = False
    similarity: int | None = None
    old_mode: str | None = None
    new_mode: str | None = None

    @property
    def path(self) -> str:
        """Return the display path for this file diff."""
        return self.new_path or self.old_path or "<unknown>"

    @property
    def additions(self) -> int:
        """Return the number of added lines in this file."""
        return sum(hunk.additions for hunk in self.hunks)

    @property
    def deletions(self) -> int:
        """Return the number of removed lines in this file."""
        return sum(hunk.deletions for hunk in self.hunks)

    @property
    def changed_lines(self) -> int:
        """Return additions plus deletions for this file."""
        return self.additions + self.deletions

    @property
    def all_lines(self) -> tuple[DiffLine, ...]:
        """Return all parsed hunk lines in order."""
        lines: list[DiffLine] = []
        for hunk in self.hunks:
            lines.extend(hunk.lines)
        return tuple(lines)


@dataclass(frozen=True)
class Diff:
    """A parsed unified diff containing zero or more file diffs."""

    files: tuple[FileDiff, ...]

    @property
    def additions(self) -> int:
        """Return total added lines across all files."""
        return sum(file_diff.additions for file_diff in self.files)

    @property
    def deletions(self) -> int:
        """Return total removed lines across all files."""
        return sum(file_diff.deletions for file_diff in self.files)

    @property
    def changed_lines(self) -> int:
        """Return total changed lines across all files."""
        return self.additions + self.deletions

    def file_by_path(self, path: str) -> FileDiff | None:
        """Return the file diff for ``path`` if present."""
        for file_diff in self.files:
            if file_diff.path == path:
                return file_diff
        return None


_HUNK_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?:.*)$"
)
_QUOTED_TOKEN_RE = re.compile(r'"(?:\\.|[^"\\])*"')


def parse_diff(text: str) -> Diff:
    """Parse a unified Git diff.

    Empty input returns an empty diff. Malformed Git diffs raise
    :class:`DiffParseError` instead of returning partial data.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.strip():
        return Diff(files=())

    lines = normalized.split("\n")
    if normalized.endswith("\n"):
        # Drop the split artifact after the final newline so it is not
        # mistaken for a trailing blank context line inside a hunk.
        lines.pop()
    files: list[FileDiff] = []
    index = 0

    while index < len(lines):
        if not lines[index].startswith("diff --git "):
            index += 1
            continue

        file_diff, index = _parse_file(lines, index)
        files.append(file_diff)

    return Diff(files=tuple(files))


def _parse_file(lines: list[str], start_index: int) -> tuple[FileDiff, int]:
    header = lines[start_index]
    old_path, new_path = _parse_git_header(header)

    status = FileStatus.MODIFIED
    hunks: list[Hunk] = []
    is_binary = False
    similarity: int | None = None
    old_mode: str | None = None
    new_mode: str | None = None
    saw_new_file = False
    saw_deleted_file = False

    index = start_index + 1

    while index < len(lines):
        line = lines[index]

        if line.startswith("diff --git "):
            break

        if line.startswith("similarity index "):
            similarity = _parse_percent(line.removeprefix("similarity index "))
            index += 1
            continue

        if line.startswith("dissimilarity index "):
            index += 1
            continue

        if line.startswith("rename from "):
            old_path = _parse_header_path(line.removeprefix("rename from "))
            status = FileStatus.RENAMED
            index += 1
            continue

        if line.startswith("rename to "):
            new_path = _parse_header_path(line.removeprefix("rename to "))
            status = FileStatus.RENAMED
            index += 1
            continue

        if line.startswith("copy from "):
            old_path = _parse_header_path(line.removeprefix("copy from "))
            index += 1
            continue

        if line.startswith("copy to "):
            new_path = _parse_header_path(line.removeprefix("copy to "))
            index += 1
            continue

        if line.startswith("old mode "):
            old_mode = line.removeprefix("old mode ").strip()
            index += 1
            continue

        if line.startswith("new mode "):
            new_mode = line.removeprefix("new mode ").strip()
            index += 1
            continue

        if line.startswith("new file mode "):
            saw_new_file = True
            new_mode = line.removeprefix("new file mode ").strip()
            index += 1
            continue

        if line.startswith("deleted file mode "):
            saw_deleted_file = True
            old_mode = line.removeprefix("deleted file mode ").strip()
            index += 1
            continue

        if line.startswith("index "):
            index += 1
            continue

        if line.startswith("Binary files ") and line.endswith(" differ"):
            is_binary = True
            index += 1
            continue

        if line.startswith("GIT binary patch"):
            is_binary = True
            index += 1
            while index < len(lines) and not lines[index].startswith("diff --git "):
                index += 1
            break

        if line.startswith("--- "):
            old_path = _parse_header_path(line[4:])
            index += 1
            continue

        if line.startswith("+++ "):
            new_path = _parse_header_path(line[4:])
            index += 1
            continue

        if line.startswith("@@ "):
            hunk, index = _parse_hunk(lines, index)
            hunks.append(hunk)
            continue

        index += 1

    status = _update_status(
        status,
        old_path,
        new_path,
        saw_new_file,
        saw_deleted_file,
    )

    if old_path is None and new_path is None and not is_binary and not hunks:
        raise DiffParseError("Malformed Git diff: missing file paths.")

    if old_path is None:
        status = FileStatus.ADDED
    if new_path is None:
        status = FileStatus.DELETED

    return (
        FileDiff(
            old_path=old_path,
            new_path=new_path,
            status=status,
            hunks=tuple(hunks),
            is_binary=is_binary,
            similarity=similarity,
            old_mode=old_mode,
            new_mode=new_mode,
        ),
        index,
    )


def _parse_hunk(lines: list[str], start_index: int) -> tuple[Hunk, int]:
    header = lines[start_index]
    match = _HUNK_RE.match(header)
    if match is None:
        raise DiffParseError(f"Malformed hunk header: {header!r}")

    old_start = int(match.group(1))
    old_count = int(match.group(2) or "1")
    new_start = int(match.group(3))
    new_count = int(match.group(4) or "1")

    index = start_index + 1
    old_remaining = old_count
    new_remaining = new_count
    old_lineno = old_start
    new_lineno = new_start
    parsed_lines: list[DiffLine] = []

    while index < len(lines) and (old_remaining > 0 or new_remaining > 0):
        line = lines[index]

        if line.startswith("diff --git ") or line.startswith("@@ "):
            break

        if line.startswith("\\"):
            if parsed_lines:
                last = parsed_lines[-1]
                parsed_lines[-1] = DiffLine(
                    kind=last.kind,
                    content=last.content,
                    old_lineno=last.old_lineno,
                    new_lineno=last.new_lineno,
                )
            index += 1
            continue

        if line == "":
            kind = LineKind.CONTEXT
            content = ""
        elif line[0] == "+":
            kind = LineKind.ADDED
            content = line[1:]
        elif line[0] == "-":
            kind = LineKind.REMOVED
            content = line[1:]
        elif line[0] == " ":
            kind = LineKind.CONTEXT
            content = line[1:]
        else:
            raise DiffParseError(f"Malformed hunk line: {line!r}")

        if kind is LineKind.ADDED:
            if new_remaining <= 0:
                raise DiffParseError("Malformed hunk: too many added lines.")
            parsed_lines.append(
                DiffLine(
                    kind=kind,
                    content=content,
                    old_lineno=None,
                    new_lineno=new_lineno,
                )
            )
            new_lineno += 1
            new_remaining -= 1
        elif kind is LineKind.REMOVED:
            if old_remaining <= 0:
                raise DiffParseError("Malformed hunk: too many removed lines.")
            parsed_lines.append(
                DiffLine(
                    kind=kind,
                    content=content,
                    old_lineno=old_lineno,
                    new_lineno=None,
                )
            )
            old_lineno += 1
            old_remaining -= 1
        else:
            if old_remaining <= 0 or new_remaining <= 0:
                raise DiffParseError("Malformed hunk: too many context lines.")
            parsed_lines.append(
                DiffLine(
                    kind=kind,
                    content=content,
                    old_lineno=old_lineno,
                    new_lineno=new_lineno,
                )
            )
            old_lineno += 1
            new_lineno += 1
            old_remaining -= 1
            new_remaining -= 1

        index += 1

    if old_remaining != 0 or new_remaining != 0:
        raise DiffParseError("Malformed hunk: line counts do not match the header.")

    return (
        Hunk(
            header=header,
            old_start=old_start,
            old_count=old_count,
            new_start=new_start,
            new_count=new_count,
            lines=tuple(parsed_lines),
        ),
        index,
    )


def _parse_git_header(line: str) -> tuple[str | None, str | None]:
    """Parse a Git header, accounting for unquoted path spaces."""
    value = line.removeprefix("diff --git ")

    if value.startswith('"'):
        match = _QUOTED_TOKEN_RE.match(value)
        if match is None:
            raise DiffParseError("Malformed Git diff header.")

        old = match.group()
        new = value[match.end() :].lstrip(" ")

        return (
            _normalize_path(old, "a/"),
            _normalize_path(new, "b/"),
        )

    # For unchanged paths, prefer a separator that produces
    # identical old and new filenames.
    for match in re.finditer(r' (?=b/|"b/)', value):
        old = value[: match.start()]
        new = value[match.start() + 1 :]

        normalized_old = _normalize_path(old, "a/")
        normalized_new = _normalize_path(new, "b/")

        if normalized_old == normalized_new:
            return normalized_old, normalized_new

    old, separator, new = value.partition(" b/")
    if not separator:
        old, separator, new = value.partition(" ")

    if not separator:
        raise DiffParseError("Malformed Git diff header.")

    return (
        _normalize_path(old, "a/"),
        _normalize_path(new, "b/"),
    )


def _parse_quoted_path(value: str) -> str:
    try:
        tokens = shlex.split(value)
    except ValueError as exc:
        raise DiffParseError(f"Malformed quoted path: {value!r}") from exc

    if len(tokens) != 1:
        raise DiffParseError(f"Malformed quoted path: {value!r}")

    return tokens[0]


def _normalize_path(value: str, prefix: str) -> str | None:
    if value.startswith('"'):
        value = _parse_quoted_path(value)
    if value == "/dev/null":
        return None
    if value.startswith(prefix):
        return value[len(prefix) :]
    return value


def _update_status(
    current: FileStatus,
    old_path: str | None,
    new_path: str | None,
    saw_new_file: bool,
    saw_deleted_file: bool,
) -> FileStatus:
    if saw_new_file:
        return FileStatus.ADDED
    if saw_deleted_file:
        return FileStatus.DELETED
    if old_path and new_path and old_path != new_path:
        return FileStatus.RENAMED
    if current is FileStatus.RENAMED:
        return FileStatus.RENAMED
    return FileStatus.MODIFIED


def _parse_percent(value: str) -> int:
    stripped = value.strip().removesuffix("%")
    try:
        return int(stripped)
    except ValueError as exc:
        raise DiffParseError(f"Malformed similarity index: {value!r}") from exc


def _parse_header_path(value: str) -> str | None:
    stripped = value.strip()
    if stripped == "/dev/null":
        return None
    if stripped.startswith('"'):
        stripped = _parse_quoted_path(stripped)
    if "\t" in stripped:
        stripped = stripped.split("\t", 1)[0]
    if stripped.startswith(("a/", "b/")):
        stripped = stripped[2:]
    return stripped
