"""The 7 core objects. INPUT is frozen: it is never mixed with INTERPRETATION."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional
import time


class Decision(str, Enum):
    ACT = "ACT"            # high confidence -> process immediately
    VERIFY = "VERIFY"      # medium -> ask for confirming context
    ASK = "ASK"            # low / ambiguous -> never guess, ask
    PASS_THROUGH = "PASS_THROUGH"  # nothing to repair, original is used as is


@dataclass(frozen=True)
class Input:
    """What the user actually said (raw STT). Immutable."""
    raw: str
    source: str = "stt"
    ts: float = field(default_factory=time.time)


@dataclass
class Context:
    """Current/previous conversation and task state."""
    user_terms: list[str] = field(default_factory=list)   # user's own vocabulary
    recent_text: list[str] = field(default_factory=list)  # previous utterances
    task_goal: str = ""


@dataclass
class Interpretation:
    """One candidate reading of the input. Separate object from Input."""
    text: str
    kind: str                       # "original" | "repair" | "learned"
    score: float = 0.0
    evidence: dict[str, float] = field(default_factory=dict)
    replaced: list[tuple[str, str]] = field(default_factory=list)  # (heard, meant)


@dataclass
class Trace:
    """Why it was interpreted this way."""
    input_raw: str
    candidates: list[dict[str, Any]]
    chosen: Optional[str]
    decision: Decision
    reason: str
    ts: float = field(default_factory=time.time)


@dataclass
class Action:
    name: str
    run: Callable[[str], Any]


@dataclass
class Result:
    ok: bool
    output: Any = None
    error: str = ""


@dataclass
class Learning:
    """Improvement info derived from TRACE (pattern -> meaning)."""
    heard: str
    meant: str
    confirmations: int = 1
    failures: int = 0
