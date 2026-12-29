from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from pytest_pseudo.targets import find_targets, iter_python_files, normalize_code

SOURCE = textwrap.dedent(
    '''
    import abc
    from typing import Protocol


    def plain(x):
        return x + 1


    async def fetch() -> int:
        """Docstring."""
        return 1


    def gen():
        def inner():
            yield 0
        yield 1


    def side(items):
        def helper():
            return 5
        items.append(helper())


    class Shape:
        def area(self) -> float:
            return 1.0

        class Inner:
            def deep(self) -> str:
                return "x"

        def __repr__(self):
            return "Shape"

        @abc.abstractmethod
        def draw(self):
            pass

        @staticmethod
        def todo():
            raise NotImplementedError("later")


    class Drawable(Protocol):
        def draw(self) -> None:
            print("never")


    def skipped(x):  # pseudo: skip
        return x


    def one_liner(): return 42
    '''
)


@pytest.fixture
def targets():
    return {t.qualname: t for t in find_targets(Path("m.py"), "m.py", None, source=SOURCE)}


def test_finds_all_top_level_and_methods(targets) -> None:
    assert set(targets) == {
        "plain",
        "fetch",
        "gen",
        "side",
        "Shape.area",
        "Shape.Inner.deep",
        "Shape.__repr__",
        "Shape.draw",
        "Shape.todo",
        "Drawable.draw",
        "skipped",
        "one_liner",
    }


def test_attributes(targets) -> None:
    fetch = targets["fetch"]
    assert fetch.is_async is True
    assert fetch.returns == "int"
    assert fetch.returns_value is True
    assert fetch.body_start == fetch.lineno + 2  # docstring is not part of the body range
    assert targets["gen"].is_generator is True
    assert targets["side"].is_generator is False
    assert targets["side"].returns_value is False  # helper's return is in a nested scope
    assert targets["plain"].returns is None
    assert targets["one_liner"].body_start == targets["one_liner"].lineno


def test_skip_reasons(targets) -> None:
    assert targets["Shape.__repr__"].skip_reason
    assert targets["Shape.draw"].skip_reason == "@abstractmethod"
    assert targets["Shape.todo"].skip_reason == "body is already trivial"
    assert targets["Drawable.draw"].skip_reason == "Protocol method"
    assert targets["skipped"].skip_reason == "skip comment"
    assert targets["plain"].skip_reason is None


def test_changed_lines_filter() -> None:
    lines = SOURCE.splitlines()
    plain_line = next(i for i, line in enumerate(lines, 1) if "return x + 1" in line)
    found = find_targets(Path("m.py"), "m.py", {plain_line}, source=SOURCE)
    assert [t.qualname for t in found] == ["plain"]


def test_fingerprint_ignores_whitespace_and_line_moves() -> None:
    a = find_targets(Path("m.py"), "m.py", None, source="def f(x):\n    return x+1\n")[0]
    b = find_targets(Path("m.py"), "m.py", None, source="\n\n\ndef f(x):\n    # note\n    return  x+1\n")[0]
    c = find_targets(Path("m.py"), "m.py", None, source="def f(x):\n    return x+2\n")[0]
    assert a.fingerprint == b.fingerprint
    assert a.fingerprint != c.fingerprint
    assert len(a.fingerprint) == 16


def test_normalize_code() -> None:
    assert normalize_code("\n  a  =  1\n  # c\n\n  b\n") == "a = 1\nb"


def test_iter_python_files(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "b.txt").write_text("", encoding="utf-8")
    (tmp_path / "top.py").write_text("", encoding="utf-8")
    found = [rel for _, rel in iter_python_files(tmp_path, ["pkg", "top.py", "pkg/a.py", "missing"])]
    assert found == ["pkg/a.py", "top.py"]


def test_nested_scopes_do_not_change_the_outer_function() -> None:
    source = (
        "def outer(items):\n"
        "    make = lambda: (yield)\n"
        "    class Local:\n"
        "        def value(self):\n"
        "            return 1\n"
        "        def gen(self):\n"
        "            yield 2\n"
        "    items.append(make)\n"
    )
    (target,) = find_targets(Path("m.py"), "m.py", None, source=source)
    assert target.is_generator is False
    assert target.returns_value is False
