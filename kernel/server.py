"""MCP stdio wrapper over kernel.core. Requires mcp>=1.6,<2 (mcp 2.x removed mcp.server.fastmcp)."""
import json, platform, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp.server.fastmcp import FastMCP
from kernel import core

mcp = FastMCP("sigol-universal-kernel")


@mcp.tool()
def kernel_status() -> dict:
    """Read-only runtime facts and the fixed action registry."""
    return {"kernel": "SIGOL Universal Kernel", "version": core.KERNEL_VERSION, "mode": "terminal_only",
            "python": platform.python_version(), "os": platform.platform(),
            "actions": sorted(core.ALLOWED_ACTIONS), "arbitrary_shell": False, "self_modification": False}


@mcp.tool()
def kernel_validate_policy(policy_json: str) -> dict:
    """Validate a policy document against the strict schema."""
    return core.validate_policy(policy_json)


@mcp.tool()
def kernel_execute(workspace: str, action: str, policy_json: str = "", anchor_json: str = "") -> dict:
    """Execute one fixed allowlisted action. If policy_json is given it is ENFORCED. anchor_json
    ({"records":n,"head_hash":h}) makes verify_audit detect truncation."""
    return core.run_action(workspace, action, policy_json, json.loads(anchor_json) if anchor_json else None)


@mcp.tool()
def kernel_hash_file(workspace: str, relative_path: str) -> dict:
    """SHA-256 of an existing regular file confined to the workspace."""
    return core.hash_file(workspace, relative_path)


if __name__ == "__main__":
    mcp.run(transport="stdio")
