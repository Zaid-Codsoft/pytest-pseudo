"""Find the functions to check: libcst positions mapped against changed lines."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider

SKIP_COMMENT = re.compile(r"#\s*pseudo:\s*skip\b", re.IGNORECASE)
SKIP_DECORATORS = frozenset({"abstractmethod", "overload", "pseudo_skip", "skip"})
SKIP_DUNDERS = frozenset({"__repr__", "__str__", "__format__", "__del__", "__rich_repr__"})
PROTOCOL_BASES = frozenset({"Protocol"})


@dataclass(frozen=True)
class Target:
    """One function or method whose body may be replaced."""

    path: Path
    relpath: str
    qualname: str
    lineno: int
    body_start: int
    end_line: int
    is_async: bool
    is_generator: bool
    returns: str | None
    returns_value: bool
    body_code: str
    skip_reason: str | None = None

    @property
    def fingerprint(self) -> str:
        """Stable id that survives line shifts: path, name and normalised body."""
        raw = f"{self.relpath}::{self.qualname}::{normalize_code(self.body_code)}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def normalize_code(code: str) -> str:
    """Collapse whitespace and drop comment-only lines so formatting changes don't matter."""
    lines = []
    for line in code.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(" ".join(stripped.split()))
    return "\n".join(lines)


def _decorator_name(decorator: cst.Decorator) -> str:
    node: cst.BaseExpression = decorator.decorator
    if isinstance(node, cst.Call):
        node = node.func
    if isinstance(node, cst.Attribute):
        return node.attr.value
    if isinstance(node, cst.Name):
        return node.value
    return ""


def _base_name(arg: cst.Arg) -> str:
    node = arg.value
    if isinstance(node, cst.Subscript):
        node = node.value
    if isinstance(node, cst.Attribute):
        return node.attr.value
    if isinstance(node, cst.Name):
        return node.value
    return ""


class _BodyScanner(cst.CSTVisitor):
    """Find yields and value returns in a body, ignoring nested scopes."""

    def __init__(self) -> None:
        self.has_yield = False
        self.returns_value = False

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        return False

    # A class body cannot hold a yield or return, and its methods are stopped
    # by visit_FunctionDef, so classes need no handler of their own.
    def visit_Lambda(self, node: cst.Lambda) -> bool:
        return False

    def visit_Yield(self, node: cst.Yield) -> None:
        self.has_yield = True

    def visit_Return(self, node: cst.Return) -> None:
        value = node.value
        if value is not None and not (isinstance(value, cst.Name) and value.value == "None"):
            self.returns_value = True


def body_statements(body: cst.BaseSuite) -> Sequence[cst.CSTNode]:
    """Statements of a function body, without a leading docstring."""
    statements: Sequence[cst.CSTNode] = list(body.body)
    if statements and _is_docstring(statements[0]):
        statements = statements[1:]
    return statements


def _is_docstring(node: cst.CSTNode) -> bool:
    if isinstance(node, cst.SimpleStatementLine) and len(node.body) == 1:
        expr = node.body[0]
        return isinstance(expr, cst.Expr) and isinstance(
            expr.value, (cst.SimpleString, cst.ConcatenatedString)
        )
    return False


def _is_trivial(body: cst.BaseSuite) -> bool:
    """True when the body already does nothing (pass, ..., return None, raise NotImplementedError)."""
    statements = body_statements(body)
    if not statements:
        return True
    if len(statements) != 1:
        return False
    stmt = statements[0]
    small: Sequence[cst.BaseSmallStatement]
    if isinstance(stmt, cst.SimpleStatementLine):
        small = stmt.body
    elif isinstance(stmt, cst.BaseSmallStatement):
        small = [stmt]
    else:
        return False
    if len(small) != 1:
        return False
    item = small[0]
    if isinstance(item, cst.Pass):
        return True
    if isinstance(item, cst.Expr) and isinstance(item.value, cst.Ellipsis):
        return True
    if isinstance(item, cst.Return):
        return item.value is None or (isinstance(item.value, cst.Name) and item.value.value == "None")
    if isinstance(item, cst.Raise) and item.exc is not None:
        exc = item.exc.func if isinstance(item.exc, cst.Call) else item.exc
        return isinstance(exc, cst.Name) and exc.value == "NotImplementedError"
    return False


class _Collector(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (PositionProvider,)

    def __init__(self, module: cst.Module, source_lines: list[str]) -> None:
        self.module = module
        self.source_lines = source_lines
        self.class_stack: list[tuple[str, bool]] = []
        self.function_depth = 0
        self.found: list[tuple[cst.FunctionDef, str, str | None]] = []

    # libcst calls leave_* even when visit_* returned False, so every visit pushes
    # exactly one entry and every leave pops one.
    def visit_ClassDef(self, node: cst.ClassDef) -> bool:
        if self.function_depth:
            self.class_stack.append(("", False))
            return False
        is_protocol = any(_base_name(arg) in PROTOCOL_BASES for arg in node.bases)
        self.class_stack.append((node.name.value, is_protocol))
        return True

    def leave_ClassDef(self, original_node: cst.ClassDef) -> None:
        self.class_stack.pop()

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        self.function_depth += 1
        if self.function_depth > 1:
            return False  # nested functions are covered by their outer function
        qualname = ".".join([name for name, _ in self.class_stack] + [node.name.value])
        self.found.append((node, qualname, self._skip_reason(node)))
        return True

    def leave_FunctionDef(self, original_node: cst.FunctionDef) -> None:
        self.function_depth -= 1

    def _skip_reason(self, node: cst.FunctionDef) -> str | None:
        position = self.get_metadata(PositionProvider, node)
        body_pos = self.get_metadata(PositionProvider, node.body)
        header = self.source_lines[position.start.line - 1 : max(body_pos.start.line, position.start.line)]
        if any(SKIP_COMMENT.search(line) for line in header):
            return "skip comment"
        names = {_decorator_name(dec) for dec in node.decorators}
        if names & SKIP_DECORATORS:
            return f"@{sorted(names & SKIP_DECORATORS)[0]}"
        if node.name.value in SKIP_DUNDERS:
            return f"{node.name.value} is excluded by default"
        if self.class_stack and self.class_stack[-1][1]:
            return "Protocol method"
        if _is_trivial(node.body):
            return "body is already trivial"
        return None


def find_targets(
    path: Path,
    relpath: str,
    changed: set[int] | None = None,
    *,
    source: str | None = None,
) -> list[Target]:
    """Return functions in ``path``; only those touching ``changed`` lines when given.

    ``changed=None`` means every function. Raises ``cst.ParserSyntaxError`` for
    files libcst cannot parse.
    """
    text = source if source is not None else path.read_text(encoding="utf-8")
    module = cst.parse_module(text)
    wrapper = MetadataWrapper(module, unsafe_skip_copy=True)
    collector = _Collector(module, text.splitlines())
    wrapper.visit(collector)
    positions = wrapper.resolve(PositionProvider)

    targets: list[Target] = []
    for node, qualname, skip in collector.found:
        pos = positions[node]
        start, end = pos.start.line, pos.end.line
        if changed is not None and not any(start <= line <= end for line in changed):
            continue
        body_start = positions[node.body].start.line
        statements = body_statements(node.body)
        if statements:
            body_start = positions[statements[0]].start.line
        scanner = _BodyScanner()
        node.body.visit(scanner)
        returns = module.code_for_node(node.returns.annotation) if node.returns else None
        targets.append(
            Target(
                path=path,
                relpath=relpath,
                qualname=qualname,
                lineno=start,
                body_start=body_start,
                end_line=end,
                is_async=node.asynchronous is not None,
                is_generator=scanner.has_yield,
                returns=returns,
                returns_value=scanner.returns_value,
                body_code=module.code_for_node(node.body),
                skip_reason=skip,
            )
        )
    return targets


def iter_python_files(root: Path, paths: Iterable[str]) -> Iterable[tuple[Path, str]]:
    """Yield ``(absolute path, POSIX relpath)`` for every .py file under ``paths``."""
    seen: set[Path] = set()
    for entry in paths:
        base = (root / entry).resolve()
        candidates = [base] if base.is_file() else sorted(base.rglob("*.py")) if base.is_dir() else []
        for file in candidates:
            if file.suffix != ".py" or file in seen:
                continue
            seen.add(file)
            try:
                rel = file.relative_to(root.resolve()).as_posix()
            except ValueError:
                continue
            yield file, rel
