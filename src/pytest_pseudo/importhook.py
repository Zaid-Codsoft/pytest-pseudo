"""Serve a mutated module from memory, so no file on disk ever changes."""

from __future__ import annotations

import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
from collections.abc import Callable, Sequence
from types import CodeType, ModuleType


def same_file(a: str, b: str) -> bool:
    """Compare paths the way the filesystem does (case-insensitive on Windows)."""
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


class _MutantLoader(importlib.machinery.SourceFileLoader):
    """A source loader that compiles the mutated text and never reads or writes .pyc."""

    def __init__(self, fullname: str, path: str, source: str, on_load: Callable[[], None]) -> None:
        super().__init__(fullname, path)
        self._source = source
        self._on_load = on_load

    def get_code(self, fullname: str) -> CodeType:
        self._on_load()
        return compile(self._source, self.path, "exec", dont_inherit=True)

    def get_source(self, fullname: str) -> str:
        return self._source


class MutantFinder(importlib.abc.MetaPathFinder):
    """Meta path finder that swaps in mutated source for exactly one file."""

    def __init__(self, target_path: str, source: str, on_load: Callable[[], None]) -> None:
        self.target_path = target_path
        self.source = source
        self.on_load = on_load

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or not spec.origin or not spec.has_location:
            return None
        if not same_file(spec.origin, self.target_path):
            return None
        loader = _MutantLoader(fullname, spec.origin, self.source, self.on_load)
        return importlib.util.spec_from_file_location(
            fullname,
            spec.origin,
            loader=loader,
            submodule_search_locations=spec.submodule_search_locations,
        )


def install(target_path: str, source: str, on_load: Callable[[], None]) -> MutantFinder:
    """Put a MutantFinder first on ``sys.meta_path`` and return it."""
    finder = MutantFinder(target_path, source, on_load)
    sys.meta_path.insert(0, finder)
    return finder
