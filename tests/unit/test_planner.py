from __future__ import annotations

from pathlib import Path

import pytest

from pytest_pseudo.planner import MutationError, apply_mutant, mutants_for, plan
from pytest_pseudo.targets import find_targets


def labels(annotation, *, returns_value=True, is_generator=False):
    return [m.code for m in mutants_for(annotation, returns_value=returns_value, is_generator=is_generator)]


@pytest.mark.parametrize(
    ("annotation", "expected"),
    [
        (None, ["return None"]),
        ("None", ["pass"]),
        ("bool", ["return True", "return False"]),
        ("int", ["return 0", "return 1"]),
        ("float", ["return 0.0", "return 1.0"]),
        ("str", ['return ""', 'return "A"']),
        ("bytes", ['return b""', 'return b"A"']),
        ("list[int]", ["return []"]),
        ("typing.List[int]", ["return []"]),
        ("Sequence[str]", ["return []"]),
        ("dict[str, int]", ["return {}"]),
        ("Mapping[str, int]", ["return {}"]),
        ("set[int]", ["return set()"]),
        ("frozenset[int]", ["return frozenset()"]),
        ("tuple[int, ...]", ["return ()"]),
        ("Optional[int]", ["return None", "return 0", "return 1"]),
        ("int | None", ["return None", "return 0", "return 1"]),
        ("Union[bool, str]", ["return True", "return False", 'return ""', 'return "A"']),
        ("'Optional[str]'", ["return None", 'return ""', 'return "A"']),
        ("Optional[dict[str, list[int]]]", ["return None", "return {}"]),
        ("Path", ["return None"]),
        ("NoReturn", []),
        ("typing.Never", []),
    ],
)
def test_mutants_for_annotation(annotation, expected) -> None:
    assert labels(annotation) == expected


def test_unannotated_without_value_return_does_nothing() -> None:
    assert labels(None, returns_value=False) == ["pass"]


def test_generator_wins_over_annotation() -> None:
    assert labels("Iterator[int]", is_generator=True) == ["return\nyield"]


def _target(source: str, name: str):
    return next(t for t in find_targets(Path("m.py"), "m.py", None, source=source) if t.qualname == name)


def test_plan_drops_mutant_equal_to_original() -> None:
    source = "def yes() -> bool:\n    return True\n"
    assert [m.code for m in plan(_target(source, "yes"))] == ["return False"]


def test_plan_skips_skipped_targets() -> None:
    source = "def f(x):  # pseudo: skip\n    return x\n"
    assert plan(_target(source, "f")) == []


def test_apply_mutant_keeps_docstring_and_compiles() -> None:
    source = (
        'class A:\n    def m(self) -> int:\n        """Doc."""\n        x = 1\n        return x\n\nY = 2\n'
    )
    target = _target(source, "A.m")
    mutated = apply_mutant(source, target, plan(target)[1])
    assert '"""Doc."""' in mutated
    assert "return 1" in mutated
    assert "x = 1" not in mutated
    assert "Y = 2" in mutated
    namespace: dict[str, object] = {}
    exec(compile(mutated, "m.py", "exec"), namespace)
    assert namespace["A"]().m() == 1  # type: ignore[operator]


def test_apply_mutant_on_one_liner_and_generator() -> None:
    source = "def f(): return 5\n\ndef g():\n    yield 1\n"
    mutated = apply_mutant(source, _target(source, "f"), plan(_target(source, "f"))[0])
    compile(mutated, "m.py", "exec")
    gen = _target(source, "g")
    mutated = apply_mutant(source, gen, plan(gen)[0])
    namespace: dict[str, object] = {}
    exec(compile(mutated, "m.py", "exec"), namespace)
    assert list(namespace["g"]()) == []  # type: ignore[operator]


def test_apply_mutant_missing_function() -> None:
    source = "def f():\n    return 1\n"
    target = _target(source, "f")
    with pytest.raises(MutationError):
        apply_mutant("x = 1\n", target, plan(target)[0])


def test_mutant_label() -> None:
    assert mutants_for(None, returns_value=False, is_generator=True)[0].label == "return; yield"
