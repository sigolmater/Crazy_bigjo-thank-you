"""GPT assembly loop: provider generates -> static check + compile -> feed issues back -> repair.
The provider is pluggable. No real LLM provider is wired (needs API key + approval): BLOCKED."""
from __future__ import annotations
from typing import Protocol
from .assembler import static_check, AssemblyError


class CodeGenerator(Protocol):
    def generate(self, spec: str, feedback: list[str]) -> dict[str, str]: ...


def generate_with_repair(gen: CodeGenerator, spec: str, max_rounds: int = 3):
    feedback: list[str] = []
    history = []
    for rnd in range(1, max_rounds + 1):
        files = gen.generate(spec, feedback)
        issues = []
        for path, src in files.items():
            try:
                issues += static_check(src, path)
                compile(src, path, "exec")
            except SyntaxError as e:
                issues.append(f"{path}: syntax {e}")
        history.append({"round": rnd, "issues": list(issues)})
        if not issues:
            return files, rnd, history
        feedback = issues
    raise AssemblyError(f"REJECTED after {max_rounds} rounds: {history[-1]['issues']}")
