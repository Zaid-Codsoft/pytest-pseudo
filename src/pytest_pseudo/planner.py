"""Choose trivial replacement bodies for a target and produce the mutated source."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider

from .targets import Target, _is_docstring, body_statements, normalize_code


@dataclass(frozen=True)
class Mutant:
    """One replacement body for one target."""

    description: str
    code: str  # statements that replace the body, one per line

    @property
    def label(self) -> str:
        return self.code.replace("\n", "; ")


_PASS = Mutant("does nothing", "pass")
_NONE = Mutant("returns None", "return None")
_GENERATOR = Mutant("yields nothing", "return\nyield")

_BY_TYPE: dict[str, tuple[Mutant, ...]] = {
    "none": (_PASS,),
    "bool": (Mutant("returns True", "return True"), Mutant("returns False", "return False")),
    "int": (Mutant("returns 0", "return 0"), Mutant("returns 1", "return 1")),
    "float": (Mutant("returns 0.0", "return 0.0"), Mutant("returns 1.0", "return 1.0")),
    "str": (Mutant('returns ""', 'return ""'), Mutant('returns "A"', 'return "A"')),
    "bytes": (Mutant('returns b""', 'return b""'), Mutant('returns b"A"', 'return b"A"')),
    "list": (Mutant("returns []", "return []"),),
    "sequence": (Mutant("returns []", "return []"),),
    "mutablesequence": (Mutant("returns []", "return []"),),
    "iterable": (Mutant("returns []", "return []"),),
    "collection": (Mutant("returns []", "return []"),),
    "dict": (Mutant("returns {}", "return {}"),),
    "mapping": (Mutant("returns {}", "return {}"),),
    "mutablemapping": (Mutant("returns {}", "return {}"),),
    "set": (Mutant("returns set()", "return set()"),),
    "mutableset": (Mutant("returns set()", "return set()"),),
    "abstractset": (Mutant("returns set()", "return set()"),),
    "frozenset": (Mutant("returns frozenset()", "return frozenset()"),),
    "tuple": (Mutant("returns ()", "return ()"),),
}

_NEVER_RETURNS = frozenset({"noreturn", "never"})
_SPLIT_UNION = re.compile(r"\s*\|\s*")


def _strip_quotes(annotation: str) -> str:
    text = annotation.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1].strip()
    return text


def _head(annotation: str) -> str:
    """``typing.List[int]`` -> ``list``."""
    text = annotation.split("[", 1)[0].strip()
    return text.rsplit(".", 1)[-1].lower()


def _split_top_level(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char in "[(":
            depth += 1
        elif char in "])":
            depth -= 1
        if char == sep and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()]


def _union_members(annotation: str) -> list[str] | None:
    """Members of ``X | Y``, ``Optional[X]`` or ``Union[X, Y]``; None when not a union."""
    text = _strip_quotes(annotation)
    top = _split_top_level(text, "|")
    if len(top) > 1:
        return top
    head = _head(text)
    if head in {"optional", "union"} and "[" in text and text.endswith("]"):
        inner = text[text.index("[") + 1 : -1]
        members = _split_top_level(inner, ",")
        return [*members, "None"] if head == "optional" else members
    return None


def mutants_for(annotation: str | None, *, returns_value: bool, is_generator: bool) -> list[Mutant]:
    """Pick replacement bodies from the return annotation and the original body."""
    if is_generator:
        return [_GENERATOR]
    if annotation is None:
        return [_NONE] if returns_value else [_PASS]
    members = _union_members(annotation)
    if members is not None:
        result: list[Mutant] = []
        has_none = any(_head(m) == "none" for m in members)
        if has_none:
            result.append(_NONE)
        for member in members:
            if _head(member) == "none":
                continue
            for mutant in mutants_for(member, returns_value=returns_value, is_generator=False):
                if mutant not in result and mutant is not _PASS:
                    result.append(mutant)
        return result or [_NONE]
    head = _head(_strip_quotes(annotation))
    if head in _NEVER_RETURNS:
        return []
    if head == "none":
        return [_PASS]
    return list(_BY_TYPE.get(head, (_NONE,)))


def plan(target: Target) -> list[Mutant]:
    """Mutants for a target, minus any that would leave the body unchanged."""
    if target.skip_reason:
        return []
    original = _original_statements(target.body_code)
    return [
        m
        for m in mutants_for(
            target.returns, returns_value=target.returns_value, is_generator=target.is_generator
        )
        if normalize_code(m.code) != original
    ]


def _original_statements(body_code: str) -> str:
    """Normalised statements of the original body, docstring removed."""
    try:
        suite = cst.parse_statement(f"def _f():{body_code}")
    except cst.ParserSyntaxError:
        return normalize_code(body_code)
    assert isinstance(suite, cst.FunctionDef)
    module = cst.Module(body=[])
    return normalize_code("\n".join(module.code_for_node(s) for s in body_statements(suite.body)))


class _Replacer(cst.CSTTransformer):
    METADATA_DEPENDENCIES = (PositionProvider,)

    def __init__(self, lineno: int, new_statements: Sequence[cst.BaseStatement]) -> None:
        self.lineno = lineno
        self.new_statements = new_statements
        self.replaced = False

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        if self.replaced:
            return updated_node
        position = self.get_metadata(PositionProvider, original_node)
        if position.start.line != self.lineno:
            return updated_node
        self.replaced = True
        keep: list[cst.BaseStatement] = []
        first = list(original_node.body.body)[:1]
        if first and _is_docstring(first[0]) and isinstance(first[0], cst.BaseStatement):
            keep.append(first[0])
        return updated_node.with_changes(body=cst.IndentedBlock(body=[*keep, *self.new_statements]))


class MutationError(Exception):
    """Raised when a mutant cannot be applied to the source."""


def apply_mutant(source: str, target: Target, mutant: Mutant) -> str:
    """Return ``source`` with the target's body replaced by the mutant's statements."""
    statements = [cst.parse_statement(line + "\n") for line in mutant.code.splitlines()]
    module = cst.parse_module(source)
    transformer = _Replacer(target.lineno, statements)
    new_module = MetadataWrapper(module).visit(transformer)
    if not transformer.replaced:
        raise MutationError(f"function {target.qualname} not found at line {target.lineno}")
    return new_module.code
