from __future__ import annotations

from pathlib import Path

import pytest

from helpers import git, write_files
from pytest_pseudo.diff import GitError, changed_lines, is_git_repo, parse_unified_diff, resolve_base

SAMPLE = """\
diff --git a/pkg/a.py b/pkg/a.py
index 1..2 100644
--- a/pkg/a.py
+++ b/pkg/a.py
@@ -3,0 +4,2 @@ def f():
+    x = 1
+    y = 2
@@ -10 +12 @@ def g():
-    return 1
+    return 2
@@ -20,3 +23,0 @@ def h():
-    a
-    b
-    c
diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1,2 +0,0 @@
-x = 1
-y = 2
"""


def test_parse_unified_diff() -> None:
    changed = parse_unified_diff(SAMPLE)
    assert changed == {"pkg/a.py": {4, 5, 12, 23, 24}}


def test_parse_ignores_noise() -> None:
    assert parse_unified_diff("random text\n@@ -1 +1 @@\n") == {}


def _repo(tmp_path: Path) -> Path:
    write_files(tmp_path, {"a.py": "def f():\n    return 1\n"})
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def test_changed_lines_include_worktree_and_untracked(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "a.py").write_text("def f():\n    return 2\n", encoding="utf-8")
    (root / "new.py").write_text("x = 1\n", encoding="utf-8")
    (root / "notes.txt").write_text("ignored\n", encoding="utf-8")
    changed = changed_lines(root, "main")
    assert changed == {"a.py": {2}, "new.py": None}


def test_resolve_base(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    assert resolve_base(root, "main", explicit=True) == "main"
    assert resolve_base(root, "origin/main", explicit=False) == "main"
    with pytest.raises(GitError, match="not found"):
        resolve_base(root, "nope", explicit=True)


def test_is_git_repo(tmp_path: Path) -> None:
    assert is_git_repo(tmp_path) is False
    assert is_git_repo(_repo(tmp_path)) is True
