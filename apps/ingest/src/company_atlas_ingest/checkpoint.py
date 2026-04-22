"""Resumable checkpoint: the byte offset of the last committed row block."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class Checkpoint:
    """Tiny JSON-backed checkpoint. Atomic writes via rename."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        try:
            return json.loads(self._path.read_text())
        except Exception:
            return {}

    def save(self, data: dict[str, Any]) -> None:
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, sort_keys=True))
        tmp.replace(self._path)
