"""TRACE store (append-only JSONL) + LEARNING store (pattern memory)."""
from __future__ import annotations
import json
from dataclasses import asdict
from pathlib import Path
from typing import Optional
from .models import Trace, Learning


class TraceLog:
    def __init__(self, path: Optional[str] = None):
        self.path = Path(path) if path else None
        self.items: list[Trace] = []

    def append(self, t: Trace) -> None:
        self.items.append(t)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(t), ensure_ascii=False, default=str) + "\n")


class LearningStore:
    """heard -> meant. Only user-confirmed corrections are stored (no self-teaching)."""

    def __init__(self, path: Optional[str] = None):
        self.path = Path(path) if path else None
        self.data: dict[str, Learning] = {}
        if self.path and self.path.exists():
            for k, v in json.loads(self.path.read_text(encoding="utf-8")).items():
                self.data[k] = Learning(**v)

    def confirm(self, heard: str, meant: str) -> Learning:
        cur = self.data.get(heard)
        if cur and cur.meant == meant:
            cur.confirmations += 1
        else:
            cur = Learning(heard, meant)
            self.data[heard] = cur
        self._save()
        return cur

    def reject(self, heard: str) -> None:
        cur = self.data.get(heard)
        if cur:
            cur.failures += 1
            self._save()

    def get(self, heard: str) -> Optional[Learning]:
        return self.data.get(heard)

    def strength(self, heard: str) -> float:
        l = self.data.get(heard)
        if not l:
            return 0.0
        n = l.confirmations - l.failures
        return max(0.0, min(1.0, n / (n + 1.0))) if n > 0 else 0.0

    def _save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({k: asdict(v) for k, v in self.data.items()},
                                            ensure_ascii=False, indent=1), encoding="utf-8")
