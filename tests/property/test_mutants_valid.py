"""Every planned mutant must be valid Python that keeps the function's signature."""

from __future__ import annotations

import ast
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from pytest_pseudo.planner import apply_mutant, plan
from pytest_pseudo.targets import find_targets

ANNOTATIONS = [
    None,
    "None",
    "bool",
    "int",
    "float",
    "str",
    "bytes",
    "list[int]",
    "dict[str, int]",
    "set[str]",
    "tuple[int, int]",
    "Optional[int]",
    "int | None",
    "Union[str, bytes]",
    "'Path'",
    "Any",
    "typing.Sequence[str]",
    "frozenset[int]",
    "Iterator[int]",
]
STATEMENTS = [
    "x = 1",
    "return x",
    "return None",
    "return",
    "if x:\n    return 1",
    "for i in range(3):\n    x += i",
    "yield x",
    "pass",
    "print(x)",
    "try:\n    x = 2\nexcept ValueError:\n    pass",
    "with open('f') as fh:\n    x = fh",
    "def inner():\n    return 3",
    "lambda: 4",
    "x = [i for i in range(2)]",
    "raise ValueError('no')",
    "await thing()",
]
DECORATORS = ["", "@staticmethod\n", "@property\n", "@functools.cache\n", "@decorator(1)\n"]


@st.composite
def functions(draw: st.DrawFn) -> tuple[str, bool]:
    is_async = draw(st.booleans())
    statements = draw(st.lists(st.sampled_from(STATEMENTS), min_size=1, max_size=5))
    if not is_async:
        statements = [s for s in statements if "await" not in s] or ["pass"]
    annotation = draw(st.sampled_from(ANNOTATIONS))
    docstring = draw(st.booleans())
    in_class = draw(st.booleans())
    decorator = draw(st.sampled_from(DECORATORS)) if in_class else ""
    params = "self, x=0" if in_class and decorator != "@staticmethod\n" else "x=0"
    returns = f" -> {annotation}" if annotation else ""
    body = (['"""Doc."""'] if docstring else []) + ["x = x"] + statements
    indent = "    " * (2 if in_class else 1)
    body_text = "\n".join(indent + line.replace("\n", "\n" + indent) for line in body)
    head = f"{'async ' if is_async else ''}def target({params}){returns}:\n{body_text}\n"
    if in_class:
        head = "class C:\n" + "".join("    " + line + "\n" for line in (decorator + head).splitlines())
    return "import functools\n\n" + head + "\nAFTER = 1\n", in_class


def _signature(tree: ast.Module) -> str:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "target":
            return (
                ast.dump(node.args)
                + ast.dump(node.returns or ast.Constant(None))
                + str([ast.dump(d) for d in node.decorator_list])
            )
    raise AssertionError("target not found")


@settings(max_examples=500, deadline=None)
@given(functions())
def test_every_mutant_compiles_and_keeps_signature(case: tuple[str, bool]) -> None:
    source, in_class = case
    name = "C.target" if in_class else "target"
    try:
        compile(source, "m.py", "exec")
    except SyntaxError:
        return  # e.g. yield inside async with a value return; not valid input
    target = next(t for t in find_targets(Path("m.py"), "m.py", None, source=source) if t.qualname == name)
    original = ast.parse(source)
    for mutant in plan(target):
        mutated = apply_mutant(source, target, mutant)
        tree = ast.parse(mutated)
        compile(mutated, "m.py", "exec")
        assert _signature(tree) == _signature(original)
        assert "AFTER = 1" in mutated
