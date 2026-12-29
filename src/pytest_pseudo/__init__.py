"""pytest-pseudo: find functions your tests run but would never notice breaking."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

__all__ = ["__version__", "pseudo_skip"]

__version__ = "1.0.0"

_F = TypeVar("_F", bound=Callable[..., object])


def pseudo_skip(func: _F) -> _F:
    """Mark a function so pytest-pseudo never replaces its body.

    The decorator does nothing at runtime; pytest-pseudo recognises it by name
    when it reads the source.
    """
    return func
