"""Numbered, frozen routine units (LEGO bricks). A unit = one deterministic routine with typed in/out.
IDs are permanent: MANIFEST.json stores sha256 of each unit's source; any drift is detected."""
from __future__ import annotations
import hashlib, inspect, json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REGISTRY: dict[str, "Unit"] = {}


@dataclass(frozen=True)
class Unit:
    id: str
    name: str
    takes: str          # type tag of input
    gives: str          # type tag of output
    fn: Callable
    purpose: str

    def source_hash(self) -> str:
        return hashlib.sha256(inspect.getsource(self.fn).encode()).hexdigest()


def unit(id: str, name: str, takes: str, gives: str, purpose: str):
    def deco(fn):
        if id in REGISTRY:
            raise ValueError(f"duplicate unit id {id}")
        REGISTRY[id] = Unit(id, name, takes, gives, fn, purpose)
        return fn
    return deco


class PipelineError(Exception): ...


class Pipeline:
    """Assemble units by ID. Type tags must chain (takes == previous gives). Every run is traced."""
    def __init__(self, ids: list[str], name: str = ""):
        self.ids, self.name = ids, name
        for a, b in zip(ids, ids[1:]):
            if REGISTRY[a].gives != REGISTRY[b].takes:
                raise PipelineError(f"{a}({REGISTRY[a].gives}) -> {b}({REGISTRY[b].takes}) type mismatch")

    def run(self, x, **ctx):
        trace = []
        for i in self.ids:
            before = x
            x = REGISTRY[i].fn(x, **ctx)
            trace.append({"unit": i, "changed": x != before})
        return x, trace


def _module_hashes() -> dict:
    d = Path(__file__).parent          # helpers, cost tables, lexicon and hangul tables are part of the frozen behaviour
    return {f: hashlib.sha256((d / f).read_bytes()).hexdigest() for f in ("core.py", "hangul.py", "lexicon.py")}


def manifest() -> dict:
    m = {i: {"name": u.name, "takes": u.takes, "gives": u.gives, "sha256": u.source_hash()} for i, u in sorted(REGISTRY.items())}
    m["_modules"] = _module_hashes()
    return m


MANIFEST_PATH = Path(__file__).with_name("MANIFEST.json")


def freeze() -> None:
    MANIFEST_PATH.write_text(json.dumps(manifest(), ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def check_frozen() -> list[str]:
    """Return list of drift messages (empty = every unit matches its frozen number+hash)."""
    frozen, now, bad = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")), manifest(), []
    for i in sorted(set(frozen) | set(now)):
        if i == "_modules":
            bad += [f"module {f} CHANGED" for f, h in now[i].items() if frozen.get(i, {}).get(f) != h]; continue
        if i not in now: bad.append(f"{i} REMOVED")
        elif i not in frozen: bad.append(f"{i} NEW (not frozen)")
        elif frozen[i]["sha256"] != now[i]["sha256"]: bad.append(f"{i} CHANGED")
    return bad
