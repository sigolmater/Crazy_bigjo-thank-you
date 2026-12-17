"""Control API for the Android client. The app is a controller/monitor only; trust decisions
(attestation, key release) are made here, server-side."""
from __future__ import annotations
import base64
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from .assembler import MODULES, assemble, resolve, AssemblyError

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
