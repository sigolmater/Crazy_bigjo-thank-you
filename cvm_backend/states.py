"""MOD-01 / SEC-03: only whitelisted state transitions are executable."""
from enum import Enum


class S(str, Enum):
    INIT = "INIT"
    CPU_VERIFIED = "CPU_VERIFIED"
    GPU_VERIFIED = "GPU_VERIFIED"
    LEDGER_VERIFIED = "LEDGER_VERIFIED"
    KEY_RELEASED = "KEY_RELEASED"
    RUNNING = "RUNNING"
    TERMINATED = "TERMINATED"
    FAILED = "FAILED"


ALLOWED = {
    S.INIT: {S.CPU_VERIFIED},
    S.CPU_VERIFIED: {S.GPU_VERIFIED},
    S.GPU_VERIFIED: {S.LEDGER_VERIFIED},
    S.LEDGER_VERIFIED: {S.KEY_RELEASED},
    S.KEY_RELEASED: {S.RUNNING},
    S.RUNNING: {S.TERMINATED},
    S.TERMINATED: set(),
    S.FAILED: set(),
}


class TransitionError(Exception):
    pass


class Session:
    def __init__(self):
        self.state = S.INIT
        self.history = [S.INIT]

    def to(self, new: S) -> None:
        if new == S.FAILED and self.state not in (S.TERMINATED, S.FAILED):
            ok = True                      # any live state may fail (terminal)
        else:
            ok = new in ALLOWED[self.state]
        if not ok:
            raise TransitionError(f"{self.state.value} -> {new.value} not allowed")
        self.state = new
        self.history.append(new)
