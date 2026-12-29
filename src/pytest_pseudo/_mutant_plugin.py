"""pytest plugin loaded with ``-p`` in each mutant run. Not for direct use.

Importing this module installs the import hook before pytest imports any
conftest or test module, so the mutated source is what the tests see.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .importhook import install

_SPEC = os.environ.get("PYTEST_PSEUDO_MUTANT")

if _SPEC:
    _data = json.loads(Path(_SPEC).read_text(encoding="utf-8"))
    _marker = Path(_data["applied_marker"])

    def _mark_applied() -> None:
        _marker.write_text("1", encoding="utf-8")

    install(_data["target_path"], _data["source"], _mark_applied)
