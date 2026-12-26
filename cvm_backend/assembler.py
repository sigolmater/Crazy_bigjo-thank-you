"""GPT-assembly pipeline: select MOD-xx -> resolve deps -> collect code -> static security
check -> compile check -> export. Fail-closed. (MOD numbering is this project's assumption;
the original manual was not available.)"""
from __future__ import annotations
import ast, io, zipfile
from graphlib import TopologicalSorter
from pathlib import Path

MODULES = {
    "MOD-01": ("states", []), "MOD-02": ("certs", []),
    "MOD-03": ("attestation", ["MOD-02"]), "MOD-04": ("attestation", ["MOD-02"]),
    "MOD-05": ("attestation", ["MOD-02"]), "MOD-06": ("merkle", []),
    "MOD-07": ("keyrelease", ["MOD-01"]), "MOD-08": ("keyrelease", ["MOD-01"]),
    "MOD-09": ("states", ["MOD-01"]), "MOD-10": ("merkle", ["MOD-06"]),
}
BANNED_CALLS = {"eval", "exec", "compile", "__import__"}
BANNED_IMPORTS = {"pickle", "marshal", "subprocess", "shelve"}


class AssemblyError(Exception):
    pass


def resolve(selected: list[str]) -> list[str]:
    for m in selected:
        if m not in MODULES:
            raise AssemblyError(f"unknown module {m}")
    need, stack = set(), list(selected)
    while stack:
        m = stack.pop()
        if m not in need:
            need.add(m); stack.extend(MODULES[m][1])
    ts = TopologicalSorter({m: MODULES[m][1] for m in need})
    return list(ts.static_order())


def static_check(src: str, name: str) -> list[str]:
    issues = []
    tree = ast.parse(src)
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            fname = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if fname in BANNED_CALLS:
                issues.append(f"{name}:{n.lineno} banned call {fname}")
            if fname == "system" and isinstance(f, ast.Attribute):
                issues.append(f"{name}:{n.lineno} os.system")
            for kw in n.keywords:
                if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                    issues.append(f"{name}:{n.lineno} verify=False")
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
            for m in mods:
                if m.split(".")[0] in BANNED_IMPORTS:
                    issues.append(f"{name}:{n.lineno} banned import {m}")
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and n.value.value is True:
            for t in n.targets:
                if isinstance(t, ast.Name) and "verified" in t.id.lower():
                    issues.append(f"{name}:{n.lineno} hard-coded {t.id}=True (SEC-01)")
    return issues


def assemble(selected: list[str], root: Path | None = None, extra_sources: dict | None = None) -> bytes:
    """Returns a zip of the needed source files. Raises AssemblyError on any finding."""
    root = root or Path(__file__).parent
    order = resolve(selected)
    files = {}
    for m in order:
        stem = MODULES[m][0]
        files[f"cvm/{stem}.py"] = (root / f"{stem}.py").read_text(encoding="utf-8")
    files.update(extra_sources or {})
    problems = []
    for path, src in files.items():
        try:
            problems += static_check(src, path)
            compile(src, path, "exec")
        except SyntaxError as e:
            problems.append(f"{path}: syntax {e}")
    if problems:
        raise AssemblyError("; ".join(problems))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p, s in files.items():
            z.writestr(p, s)
        z.writestr("MANIFEST.txt", "\n".join(order))
    return buf.getvalue()
