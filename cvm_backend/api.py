"""Control API for the Android client. The app is a controller/monitor only; trust decisions
(attestation, key release) are made here, server-side."""
from __future__ import annotations
import base64
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import threading, json
from .assembler import MODULES, assemble, resolve, AssemblyError
from . import merkle
from petmirror import PetMirror, Context
from layers import seed_project_workspace, LayerViolation, LayerLocked

app = FastAPI(title="SIGOL CVM Control")


class AssembleReq(BaseModel):
    modules: list[str]


@app.get("/health")
def health(): return {"status": "ok"}


@app.get("/modules")
def modules(): return {k: {"file": v[0], "deps": v[1]} for k, v in MODULES.items()}


@app.post("/assemble")
def do_assemble(req: AssembleReq):
    try:
        order = resolve(req.modules)
        blob = assemble(req.modules)
    except AssemblyError as e:
        raise HTTPException(422, f"REJECTED (fail-closed): {e}")
    return {"order": order, "bytes": len(blob), "zip_base64": base64.b64encode(blob).decode()}


@app.get("/")
def index(): return FileResponse(Path(__file__).parent / "web" / "index.html")


# ---- web pages / PWA shell ---------------------------------------------------
_WEB = Path(__file__).parent / "web"


def _f(name, media=None): return FileResponse(_WEB / name, media_type=media)


@app.get("/ledger")
def page_ledger(): return _f("ledger.html")
@app.get("/petmirror")
def page_pm(): return _f("petmirror.html")
@app.get("/manifest.json")
def manifest(): return _f("manifest.json", "application/manifest+json")
@app.get("/verify.js")
def verifyjs(): return _f("verify.js", "application/javascript")
@app.get("/nav.js")
def navjs(): return _f("nav.js", "application/javascript")
@app.get("/sw.js")
def sw(): return _f("sw.js", "application/javascript")
@app.get("/icon-{size}.png")
def icon(size: int):
    if size not in (192, 512): raise HTTPException(404)
    return _f(f"icon-{size}.png", "image/png")


# ---- transparency ledger (in-memory; production needs durable storage + signed tree heads) ----
LEDGER, _LOCK = merkle.Ledger(), threading.Lock()


class AppendReq(BaseModel):
    text: str


@app.post("/ledger/append")
def ledger_append(r: AppendReq):
    with _LOCK:
        i = LEDGER.append(r.text.encode())
        return {"index": i, "size": LEDGER.size(), "root": LEDGER.root().hex()}


@app.get("/ledger/head")
def ledger_head():
    with _LOCK: return {"size": LEDGER.size(), "root": LEDGER.root().hex()}


@app.get("/ledger/inclusion/{i}")
def ledger_inclusion(i: int):
    with _LOCK:
        if not 0 <= i < LEDGER.size(): raise HTTPException(404, "no such leaf")
        return {"index": i, "size": LEDGER.size(), "root": LEDGER.root().hex(),
                "leaf": LEDGER.leaves[i].decode(),
                "proof": [h.hex() for h in merkle.inclusion_proof(i, LEDGER.leaves)]}


@app.get("/ledger/consistency")
def ledger_consistency(first: int):
    with _LOCK:
        n = LEDGER.size()
        if not 0 < first <= n: raise HTTPException(422, "bad first size")
        return {"first": first, "second": n, "second_root": LEDGER.root().hex(),
                "first_root": merkle.mth(LEDGER.leaves[:first]).hex(),
                "proof": [h.hex() for h in merkle.consistency_proof(first, LEDGER.leaves)]}


# ---- PET-Mirror ----------------------------------------------------------------
PM = PetMirror()


class PMReq(BaseModel):
    text: str
    user_terms: list[str] = []
    recent_text: list[str] = []
    task_goal: str = ""


class PMFeedback(BaseModel):
    heard: str
    meant: str
    correct: bool = True


@app.post("/petmirror/run")
def pm_run(r: PMReq):
    out = PM.run(r.text, Context(r.user_terms, r.recent_text, r.task_goal))
    it = out["interpretation"]
    with _LOCK:   # recombination: every decision is committed to the transparency ledger
        li = LEDGER.append(json.dumps({"raw": out["input"].raw, "decision": out["decision"].value,
                                      "interpretation": it.text if it else None}, ensure_ascii=False,
                                     sort_keys=True).encode())
    return {"ledger_index": li,"raw": out["input"].raw, "decision": out["decision"].value, "reason": out["trace"].reason,
            "interpretation": it.text if it else None, "score": round(it.score, 3) if it else None,
            "kind": it.kind if it else None,
            "replaced": it.replaced if it else [],
            "candidates": [{"text": c.text, "kind": c.kind, "score": round(c.score, 3), "replaced": c.replaced} for c in out["candidates"][:5]]}


@app.post("/petmirror/feedback")
def pm_feedback(f: PMFeedback):
    PM.feedback(f.heard, f.meant, f.correct); return {"ok": True}


# ---- GPT generation: no provider wired -> fail closed ----------------------------
@app.post("/generate")
def generate(): raise HTTPException(503, "BLOCKED: no LLM provider configured (needs API key + approval)")


# ---- layered workspace ("Photoshop for work") -----------------------------------
WS = seed_project_workspace()


class LWrite(BaseModel):
    actor: str
    layer: str
    text: str
    evidence: str = "UNKNOWN"
    task: str = ""
    refs: list[str] = []


class LFlag(BaseModel):
    layer: str
    visible: bool | None = None
    locked: bool | None = None


@app.get("/layers")
def page_layers(): return _f("layers.html")


@app.get("/layers/state")
def layers_state(by: str = "layer"):
    with _LOCK:
        return {"ws": WS.export(), "rows": WS.composite(by), "weakest": WS.weakest(), "history_ok": WS.verify_history(),
                "layers": [{"name": n, "job": WS.layers[n].job, "ceiling": WS.layers[n].evidence_ceiling,
                            "visible": WS.layers[n].visible, "locked": WS.layers[n].locked, "z": i} for i, n in enumerate(WS.order)]}


@app.post("/layers/write")
def layers_write(r: LWrite):
    with _LOCK:
        try:
            it = WS.write(r.actor, r.layer, r.text, r.evidence, r.task, r.refs)
        except (LayerViolation, LayerLocked) as e:
            raise HTTPException(409, f"REJECTED: {e}")
        except (KeyError, ValueError) as e:
            raise HTTPException(422, f"REJECTED: {e!r}")
        return {"id": it.id, "effective": it.effective, "capped": it.capped}


@app.post("/layers/flag")
def layers_flag(f: LFlag):
    with _LOCK:
        if f.layer not in WS.layers: raise HTTPException(404)
        WS.set_flag(f.layer, visible=f.visible, locked=f.locked); return {"ok": True}
