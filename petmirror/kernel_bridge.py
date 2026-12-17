"""PET-Mirror EXECUTE stage -> Universal Kernel. Only a decision of ACT/PASS_THROUGH reaches here
(PetMirror.execute enforces that); the kernel then enforces its own allowlist + policy, writes the
hash-chained audit record, and the audit head is ANCHORED in the Merkle ledger (closes the kernel's
documented tail-truncation weakness)."""
from __future__ import annotations
import json
from typing import Optional
from kernel import core
from .models import Action


class KernelBridge:
    def __init__(self, workspace: str, ledger, policy_json: str = ""):
        self.workspace, self.ledger, self.policy_json = workspace, ledger, policy_json
        self.last_anchor: Optional[dict] = None
        self.last_anchor_index: Optional[int] = None

    def action(self) -> Action:
        def run(text: str):
            out = core.run_action(self.workspace, text.strip(), self.policy_json)
            if out["action"] != "verify_audit":          # verify must not move the anchor
                self.last_anchor = {"records": out["audit"]["records"], "head_hash": out["audit"]["record_hash"]}
                self.last_anchor_index = self.ledger.append(json.dumps(
                    {"kernel_anchor": self.last_anchor, "workspace": self.workspace}, sort_keys=True).encode())
            return out
        return Action("kernel", run)

    def verify(self) -> dict:
        """Read-only integrity check (not an action: needs no policy grant, writes nothing)."""
        return core.verify_audit(core.resolve_workspace(self.workspace), self.last_anchor)
