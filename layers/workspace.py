"""Layered workspace ("Photoshop for work").
 1. Each layer has one job. A worker acts AS a layer and may write only to that layer.
 2. A layer may READ only layers beneath it (z-order). Conclusions never feed back into evidence.
 3. Non-destructive: edits add revisions; nothing is overwritten. Hidden != deleted. Locked layers reject writes.
 4. Composite = flatten visible layers in z-order, one shared space. Views: by layer, or bundled by task.
 5. Weakest-link evidence: an item's effective grade is capped by the weakest item it references."""
from __future__ import annotations
import hashlib, json, time
from dataclasses import dataclass, field
from typing import Optional

EVIDENCE_RANK = {"UNKNOWN": 0, "SIM": 1, "VIRTUAL": 2, "REAL": 3}


class LayerViolation(Exception): ...
class LayerLocked(Exception): ...


@dataclass
class Item:
    id: str
    layer: str
    text: str
    evidence: str                    # claimed grade
    task: str = ""
    refs: list[str] = field(default_factory=list)   # EVIDENCE it relies on (lower layers); caps the grade
    context: list[str] = field(default_factory=list)  # lineage/intent it followed (lower layers); does NOT cap
    rev: int = 1
    supersedes: Optional[str] = None  # previous revision id (kept, non-destructive)
    effective: str = ""              # computed grade after weakest-link cap
    capped: bool = False
    ts: float = field(default_factory=time.time)


@dataclass
class Layer:
    name: str
    job: str
    evidence_ceiling: str = "REAL"   # a layer can never produce a grade above this
    visible: bool = True
    locked: bool = False
    items: dict[str, Item] = field(default_factory=dict)


class Workspace:
    def __init__(self):
        self.order: list[str] = []                   # bottom -> top
        self.layers: dict[str, Layer] = {}
        self.history: list[dict] = []                # append-only, hash-chained
        self._n = 0

    # ---- structure ---------------------------------------------------------
    def add_layer(self, name: str, job: str, evidence_ceiling: str = "REAL") -> Layer:
        if name in self.layers:
            raise ValueError(f"layer {name} exists")
        self.layers[name] = Layer(name, job, evidence_ceiling); self.order.append(name)
        self._log("add_layer", name, {"job": job, "ceiling": evidence_ceiling}); return self.layers[name]

    def z(self, name: str) -> int: return self.order.index(name)

    def set_flag(self, name: str, *, visible: Optional[bool] = None, locked: Optional[bool] = None) -> None:
        L = self.layers[name]
        if visible is not None: L.visible = visible
        if locked is not None: L.locked = locked
        self._log("flag", name, {"visible": L.visible, "locked": L.locked})

    # ---- reading: only lower layers ------------------------------------------
    def readable(self, actor: str) -> list[Item]:
        return [it for n in self.order[:self.z(actor)] for it in self.layers[n].items.values() if self._latest(it)]

    def _latest(self, it: Item) -> bool:
        return not any(o.supersedes == it.id for o in self.layers[it.layer].items.values())

    def _find(self, item_id: str) -> Item:
        for L in self.layers.values():
            if item_id in L.items: return L.items[item_id]
        raise KeyError(item_id)

    # ---- writing: only own layer ----------------------------------------------
    def write(self, actor: str, layer: str, text: str, evidence: str = "UNKNOWN", task: str = "",
              refs: Optional[list[str]] = None, supersedes: Optional[str] = None,
              context: Optional[list[str]] = None) -> Item:
        if actor != layer:
            raise LayerViolation(f"'{actor}' may not write into layer '{layer}' (layers must not mix)")
        L = self.layers[layer]
        if L.locked: raise LayerLocked(f"layer '{layer}' is locked")
        if evidence not in EVIDENCE_RANK: raise ValueError("bad evidence label")
        refs, context = refs or [], context or []
        for r in refs + context:                     # may only point at strictly lower layers
            ref = self._find(r)
            if self.z(ref.layer) >= self.z(layer):
                raise LayerViolation(f"'{layer}' may only reference lower layers; {r} is in '{ref.layer}'")
        rev, prev = 1, None
        if supersedes:
            prev = self._find(supersedes)
            if prev.layer != layer: raise LayerViolation("cannot revise another layer's item")
            rev = prev.rev + 1
        self._n += 1
        it = Item(f"{layer[:3].upper()}-{self._n}", layer, text, evidence, task, refs, context, rev, supersedes)
        it.effective, it.capped = self._effective(L, evidence, refs)
        L.items[it.id] = it
        self._log("write", layer, {"item": it.id, "rev": rev, "claimed": evidence, "effective": it.effective, "capped": it.capped})
        return it

    def _effective(self, L: Layer, claimed: str, refs: list[str]):
        rank = EVIDENCE_RANK[claimed]
        rank = min(rank, EVIDENCE_RANK[L.evidence_ceiling])
        for r in refs: rank = min(rank, EVIDENCE_RANK[self._find(r).effective])
        label = [k for k, v in EVIDENCE_RANK.items() if v == rank][0]
        return label, label != claimed

    # ---- composite --------------------------------------------------------------
    def composite(self, by: str = "layer") -> list[dict]:
        """Flatten visible layers bottom->top into one list. by='task' bundles items per task."""
        rows = []
        for n in self.order:
            L = self.layers[n]
            if not L.visible: continue
            for it in L.items.values():
                if self._latest(it):
                    rows.append({"id": it.id, "layer": n, "z": self.z(n), "task": it.task, "text": it.text,
                                 "claimed": it.evidence, "effective": it.effective, "capped": it.capped, "rev": it.rev, "refs": it.refs, "context": it.context})
        if by == "task":
            rows.sort(key=lambda r: (r["task"] or "~", r["z"]))
        return rows

    def weakest(self) -> str:
        r = [EVIDENCE_RANK[x["effective"]] for x in self.composite()]
        return [k for k, v in EVIDENCE_RANK.items() if v == (min(r) if r else 0)][0]

    def export(self) -> dict:
        return {"order": self.order, "layers": {n: {"job": L.job, "ceiling": L.evidence_ceiling, "visible": L.visible, "locked": L.locked,
                "items": len(L.items)} for n, L in self.layers.items()}, "head": self.history[-1]["hash"] if self.history else None}

    # ---- tamper-evident history ---------------------------------------------------
    def _log(self, op: str, layer: str, data: dict) -> None:
        prev = self.history[-1]["hash"] if self.history else "0" * 64
        rec = {"op": op, "layer": layer, "data": data, "prev": prev}
        rec["hash"] = hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        self.history.append(rec)

    def verify_history(self) -> bool:
        prev = "0" * 64
        for r in self.history:
            body = {k: v for k, v in r.items() if k != "hash"}
            if r["prev"] != prev or r["hash"] != hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest():
                return False
            prev = r["hash"]
        return True


def seed_project_workspace() -> Workspace:
    """This session's real work, split into layers (facts recorded earlier in this conversation)."""
    w = Workspace()
    w.add_layer("SOURCE", "사용자 원문·업로드 원본. 해석 금지", "REAL")
    w.add_layer("INTERPRET", "의도·완료조건 해석 후보", "SIM")
    w.add_layer("BUILD", "코드·산출물 (만든 것)", "VIRTUAL")
    w.add_layer("VERIFY", "실제 실행·테스트 결과만", "VIRTUAL")
    w.add_layer("ESTIMATE", "추정·가격 가설·가중치 (실측 금지)", "SIM")
    w.add_layer("REPORT", "사용자에게 올릴 문장. 아래 층만 인용", "REAL")
    s = w.write("SOURCE", "SOURCE", "SIGOL_Universal_Kernel_Plugin_v1.zip 이용 가능 여부 확인 (sha256 c90e8f3d…06b1)", "REAL", "kernel")
    s2 = w.write("SOURCE", "SOURCE", "복합 업무는 포토샵처럼 레이어로 층분리 후 한 공간에서 합성", "REAL", "layers")
    i = w.write("INTERPRET", "INTERPRET", "코드로 확정하고 대화로 답한다", "SIM", "kernel", context=[s.id])
    b = w.write("BUILD", "BUILD", "kernel/core.py 패치판(정책 강제·심볼릭 링크 거부·anchor)", "VIRTUAL", "kernel", context=[i.id])
    v = w.write("VERIFY", "VERIFY", "pytest 60 passed · MCP stdio 23/23 · E2E 12 PASS", "VIRTUAL", "kernel", [b.id])
    e = w.write("ESTIMATE", "ESTIMATE", "Developer License ₩690,000 (가격 가설)", "SIM", "price", [v.id])
    w.write("REPORT", "REPORT", "커널은 패치 후 사용 가능, 테스트 통과", "VIRTUAL", "kernel", [v.id])
    w.write("REPORT", "REPORT", "Developer License 가격은 ₩690,000", "VIRTUAL", "price", [e.id])   # over-claim -> capped to SIM
    return w
