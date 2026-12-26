"""PHASE 09: permission boundary. AUTO actions run freely; APPROVAL actions need an explicit approval token."""
AUTO = {"READ", "ANALYZE", "CREATE", "UPDATE", "EXECUTE_LOCAL"}
NEEDS_APPROVAL = {"PUBLISH", "SEND", "DELETE", "PAYMENT", "CONTRACT", "DEPLOY", "EXECUTE_EXTERNAL"}

class ApprovalRequired(PermissionError):
    pass

def authorize(action, approval=None):
    if action in AUTO:
        return True
    if action in NEEDS_APPROVAL:
        if approval and approval.get("action") == action and approval.get("by") == "USER":
            return True
        raise ApprovalRequired(action)
    raise ApprovalRequired("unknown action " + action)   # fail closed
