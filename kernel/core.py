"""Pure-stdlib kernel core (no MCP dependency) so it is testable and embeddable."""
from __future__ import annotations
import fcntl, hashlib, json, platform, time, uuid
from pathlib import Path
from typing import Any, Optional

KERNEL_VERSION = "1.0.1-patched"
ALLOWED_ACTIONS = {"runtime_facts", "workspace_status", "verify_audit"}
ZERO = "0" * 64


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_workspace(raw: str) -> Path:
    root = Path(raw).expanduser().resolve(strict=True)
    if not root.is_dir() or root == Path(root.anchor) or root == Path.home():
        raise ValueError("Workspace must be an existing dedicated directory, not root or home.")
    return root


def confined_file(root: Path, relative: str) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise ValueError("Only normalized relative paths inside the workspace are allowed.")
    target = (root / rel).resolve(strict=True)
    if not target.is_file() or not target.is_relative_to(root):
        raise ValueError("Target must be an existing regular file inside the workspace.")
    return target


def audit_path(root: Path) -> Path:
    d = root / ".sigol"
    if d.is_symlink():                                   # PATCH: audit dir must be real, not a link out
        raise ValueError(".sigol must not be a symlink.")
    d.mkdir(mode=0o700, exist_ok=True)
    if d.resolve(strict=True).parent != root:
        raise ValueError(".sigol escapes the workspace.")
    p = d / "audit.jsonl"
    if p.is_symlink():
        raise ValueError("audit.jsonl must not be a symlink.")
    return p


def append_audit(root: Path, action: str, status: str, details: dict) -> dict:
    path = audit_path(root)
    with path.open("a+", encoding="utf-8") as f:         # PATCH: serialize concurrent appenders
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        lines = f.read().splitlines()
        try:
            previous = json.loads(lines[-1])["record_hash"] if lines else ZERO
        except (json.JSONDecodeError, KeyError, TypeError):
            raise ValueError("Audit log is corrupt; refusing to extend it (fail closed).")
        record = {"ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  "event_id": str(uuid.uuid4()), "action": action, "status": status,
                  "details": details, "previous_hash": previous}
        record["record_hash"] = digest(canonical(record))
        f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
    return {"path": str(path), "record_hash": record["record_hash"], "records": len(lines) + 1}


def verify_audit(root: Path, anchor: Optional[dict] = None) -> dict:
    """anchor = {"records": n, "head_hash": h} published OUTSIDE the log (e.g. in a Merkle ledger).
    With an anchor, truncation / rollback of the log below n records is detected."""
    path = audit_path(root)
    if not path.exists():
        return {"valid": anchor is None, "records": 0, "reason": "NO_RECORDS" if anchor is None else "ANCHOR_BUT_NO_LOG"}
    previous, hashes = ZERO, []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:                                             # PATCH: corrupt line => structured FAIL
            record = json.loads(line)
            actual = record.pop("record_hash", None)
            ok = record.get("previous_hash") == previous and actual == digest(canonical(record))
        except (json.JSONDecodeError, AttributeError, TypeError):
            return {"valid": False, "records_checked": len(hashes), "failed_line": number, "reason": "CORRUPT_RECORD"}
        if not ok:
            return {"valid": False, "records_checked": len(hashes), "failed_line": number, "reason": "HASH_MISMATCH"}
        previous = actual
        hashes.append(actual)
    if anchor is not None:
        n = anchor["records"]
        if len(hashes) < n or hashes[n - 1] != anchor["head_hash"]:
            return {"valid": False, "records": len(hashes), "reason": "ANCHOR_MISMATCH_TRUNCATED_OR_REWRITTEN"}
    return {"valid": True, "records": len(hashes), "head_hash": previous}


def validate_policy(policy_json: str) -> dict:
    try:
        p = json.loads(policy_json)
        required = {"version", "workspace", "allowed_actions", "fail_closed"}
        if not isinstance(p, dict) or set(p) != required:
            return {"valid": False, "reason": "SCHEMA_KEYS_MISMATCH", "required": sorted(required)}
        if p["version"] != 1 or not isinstance(p["workspace"], str) or not p["workspace"]:
            return {"valid": False, "reason": "INVALID_VERSION_OR_WORKSPACE"}
        if not isinstance(p["allowed_actions"], list) or any(x not in ALLOWED_ACTIONS for x in p["allowed_actions"]):
            return {"valid": False, "reason": "ACTION_NOT_ALLOWLISTED"}
        if p["fail_closed"] is not True:
            return {"valid": False, "reason": "FAIL_CLOSED_REQUIRED"}
        return {"valid": True, "policy": p}
    except Exception as exc:
        return {"valid": False, "reason": type(exc).__name__}


def run_action(workspace: str, action: str, policy_json: str = "", anchor: Optional[dict] = None) -> dict:
    if action not in ALLOWED_ACTIONS:
        raise ValueError("Action is not in the kernel allowlist.")
    root = resolve_workspace(workspace)
    if policy_json:                                      # PATCH: policy is ENFORCED, denials are audited
        v = validate_policy(policy_json)
        if not v["valid"]:
            raise PermissionError(f"Policy invalid: {v['reason']}")
        p = v["policy"]
        if Path(p["workspace"]).expanduser().resolve() != root:
            raise PermissionError("Policy workspace does not match target workspace.")
        if action not in p["allowed_actions"]:
            append_audit(root, action, "DENIED", {"reason": "NOT_IN_POLICY"})
            raise PermissionError(f"Action '{action}' not permitted by policy.")
    if action == "runtime_facts":
        result = {"python": platform.python_version(), "os": platform.platform(), "architecture": platform.machine()}
    elif action == "workspace_status":
        result = {"workspace": str(root), "entries": sorted(p.name for p in root.iterdir())[:200]}
    else:
        result = verify_audit(root, anchor)
    try:
        audit = append_audit(root, action, "PASS" if result.get("valid", True) else "FAIL", result)
    except ValueError as e:
        if action != "verify_audit":
            raise
        audit = {"appended": False, "note": str(e)}      # report the FAIL; never extend a corrupt chain
    return {"action": action, "result": result, "audit": audit}


def hash_file(workspace: str, relative_path: str) -> dict:
    root = resolve_workspace(workspace)
    target = confined_file(root, relative_path)
    h = hashlib.sha256()
    with target.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    result = {"relative_path": relative_path, "bytes": target.stat().st_size, "sha256": h.hexdigest()}
    return {**result, "audit": append_audit(root, "hash_file", "PASS", result)}
