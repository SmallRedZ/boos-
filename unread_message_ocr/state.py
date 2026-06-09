from __future__ import annotations

import json
from pathlib import Path

from .config import state_path


class DedupeStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or state_path()
        self.keys: set[str] = set()
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.keys = set()
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.keys = set(data.get("dedupe_keys", []))
        except Exception:
            self.keys = set()

    def contains(self, key: str) -> bool:
        return key in self.keys

    def add_many(self, keys: list[str]) -> None:
        self.keys.update(keys)
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"dedupe_keys": sorted(self.keys)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
