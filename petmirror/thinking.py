"""THINKING_ENGINE: METHOD_A vs METHOD_B -> SIMULATOR -> EVALUATOR -> SELECTOR.
Status of simulation results is SIMULATED, never CONFIRMED, until a real run exists."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable, Any

CRITERIA = ("accuracy", "completeness", "errors", "efficiency", "reusability")
WEIGHTS = {"accuracy": 0.35, "completeness": 0.25, "errors": 0.20,
           "efficiency": 0.10, "reusability": 0.10}


@dataclass
class Method:
    name: str
    simulate: Callable[[Any], dict]   # task -> {criterion: 0..1}  ("errors": 1 = fewest)


@dataclass
class Evaluation:
    method: str
    scores: dict
    total: float
    status: str = "SIMULATED"


class ThinkingEngine:
    def evaluate(self, m: Method, task: Any) -> Evaluation:
        s = m.simulate(task)
        missing = [c for c in CRITERIA if c not in s]
        if missing:
            raise ValueError(f"{m.name}: simulator lacks criteria {missing}")
        if any(not 0.0 <= s[c] <= 1.0 for c in CRITERIA):
            raise ValueError(f"{m.name}: scores must be within 0..1")
        return Evaluation(m.name, s, sum(WEIGHTS[c] * s[c] for c in CRITERIA))

    def select(self, a: Method, b: Method, task: Any, min_gain: float = 0.05) -> dict:
        """B replaces A only if it is clearly better; ties keep the proven A."""
        ea, eb = self.evaluate(a, task), self.evaluate(b, task)
        chosen = eb if eb.total - ea.total > min_gain else ea
        return {"chosen": chosen.method, "A": ea, "B": eb,
                "reason": f"B-A={eb.total - ea.total:+.3f}, min_gain={min_gain}"}
