"""Tests for unified Git diff parsing."""

from __future__ import annotations

import pytest

from pr_sentinel.diff import (
    Diff,
    DiffParseError,
    FileStatus,
    LineKind,
    parse_diff,
)

SAMPLE_DIFF = """diff --git a/src/pr_sentinel/config.py b/src/pr_sentinel/config.py
index 1111111..2222222 100644
--- a/src/pr_sentinel/config.py
+++ b/src/pr_sentinel/config.py
@@ -1,3 +1,3 @@
 DEBUG = False
-API_KEY = "old-value"
+API_KEY = "sk-test-1234567890abcdef"
 TIMEOUT = 30
diff --git a/pyproject.toml b/pyproject.toml
index 3333333..4444444 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -10,2 +10,3 @@ description = "Example"
 dependencies = []
+dev = ["pytest>=8.0"]
 [project.urls]
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 5555555..6666666 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -8,2 +8,3 @@ jobs:
     steps:
       - uses: actions/checkout@v4
+      - run: python -m pytest
diff --git a/README.md b/README.md
index 7777777..8888888 100644
--- a/README.md
+++ b/README.md
@@ -1,1 +1,3 @@
 # PR Sentinel
+
+Deterministic pull request review for maintainers.
"""


def test_parse_diff_empty_input_returns_empty_diff() -> None:
    diff = parse_diff("")

    assert diff == Diff(files=())
    assert diff.additions == 0
    assert diff.deletions == 0
    assert diff.changed_lines == 0


def test_parse_diff_sample_counts_and_paths() -> None:
    diff = parse_diff(SAMPLE_DIFF)

    assert [file_diff.path for file_diff in diff.files] == [
        "src/pr_sentinel/config.py",
        "pyproject.toml",
        ".github/workflows/ci.yml",
        "README.md",
    ]
    assert diff.additions == 5
    assert diff.deletions == 1
    assert diff.changed_lines == 6


def test_parse_diff_tracks_line_numbers() -> None:
    diff = parse_diff(SAMPLE_DIFF)
    config = diff.file_by_path("src/pr_sentinel/config.py")

    assert config is not None
    lines = config.all_lines
    assert [line.kind for line in lines] == [
        LineKind.CONTEXT,
        LineKind.REMOVED,
        LineKind.ADDED,
        LineKind.CONTEXT,
    ]
    assert lines[1].old_lineno == 2
    assert lines[1].new_lineno is None
    assert lines[2].old_lineno is None
    assert lines[2].new_lineno == 2


def test_parse_diff_added_and_deleted_files() -> None:
    diff = parse_diff(
        """diff --git a/new.txt b/new.txt
new file mode 100644
index 0000000..1111111
--- /dev/null
+++ b/new.txt
@@ -0,0 +1 @@
+hello
diff --git a/old.txt b/old.txt
deleted file mode 100644
index 1111111..0000000
--- a/old.txt
+++ /dev/null
@@ -1 +0,0 @@
-goodbye
"""
    )

    assert diff.files[0].status is FileStatus.ADDED
    assert diff.files[0].old_path is None
    assert diff.files[0].new_path == "new.txt"
    assert diff.files[1].status is FileStatus.DELETED
    assert diff.files[1].old_path == "old.txt"
    assert diff.files[1].new_path is None


def test_parse_diff_rename_and_binary() -> None:
    diff = parse_diff(
        """diff --git a/old_name.py b/new_name.py
similarity index 92%
rename from old_name.py
rename to new_name.py
--- a/old_name.py
+++ b/new_name.py
@@ -1 +1 @@
-value = 1
+value = 2
diff --git a/assets/logo.png b/assets/logo.png
index 1111111..2222222 100644
Binary files a/assets/logo.png and b/assets/logo.png differ
"""
    )

    renamed = diff.files[0]
    binary = diff.files[1]

    assert renamed.status is FileStatus.RENAMED
    assert renamed.similarity == 92
    assert renamed.old_path == "old_name.py"
    assert renamed.new_path == "new_name.py"
    assert binary.is_binary is True
    assert binary.hunks == ()


def test_parse_diff_quoted_paths() -> None:
    diff = parse_diff(
        'diff --git "a/docs/my file.md" "b/docs/my file.md"\n'
        "index 1111111..2222222 100644\n"
        '--- "a/docs/my file.md"\n'
        '+++ "b/docs/my file.md"\n'
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n"
    )

    assert diff.files[0].path == "docs/my file.md"
    assert diff.files[0].additions == 1
    assert diff.files[0].deletions == 1


def test_parse_diff_mode_change_without_hunks() -> None:
    diff = parse_diff(
        """diff --git a/scripts/run.sh b/scripts/run.sh
old mode 100644
new mode 100755
"""
    )

    file_diff = diff.files[0]
    assert file_diff.status is FileStatus.MODIFIED
    assert file_diff.old_mode == "100644"
    assert file_diff.new_mode == "100755"
    assert file_diff.hunks == ()


def test_parse_diff_rejects_malformed_hunk_counts() -> None:
    with pytest.raises(DiffParseError, match="line counts"):
        parse_diff(
            """diff --git a/example.py b/example.py
--- a/example.py
+++ b/example.py
@@ -1,2 +1,2 @@
 value = 1
"""
        )


def test_parse_diff_rejects_malformed_hunk_line() -> None:
    with pytest.raises(DiffParseError, match="Malformed hunk line"):
        parse_diff(
            """diff --git a/example.py b/example.py
--- a/example.py
+++ b/example.py
@@ -1 +1 @@
?not-a-diff-line
"""
        )


def test_parse_diff_handles_ambiguous_unquoted_paths_with_spaces() -> None:
    diff = parse_diff(
        """diff --git a/docs/my file.md b/docs/my file.md
index 1111111..2222222 100644
--- a/docs/my file.md
+++ b/docs/my file.md
@@ -1 +1 @@
-old
+new
"""
    )

    assert diff.files[0].path == "docs/my file.md"
