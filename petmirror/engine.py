"""PET_MIRROR(): capture -> normalize -> retrieve_context -> generate_candidates
-> compare -> validate -> decide -> execute -> trace."""
from __future__ import annotations
from dataclasses import asdict
from typing import Optional
from .models import (Input, Context, Interpretation, Trace, Action, Result, Decision)
from .jamo import similarity
from .trace import TraceLog, LearningStore
from units.core import u013 as _layout_flip_exact, has_hangul
from units.hangul import qwerty_to_hangul, hangul_to_qwerty

ACT_T, VERIFY_T, MARGIN = 0.85, 0.60, 0.10   # CONFIDENCE GATE thresholds
MIN_SIM = 0.70                               # below this a token is not a repair candidate


class PetMirror:
    def __init__(self, trace: Optional[TraceLog] = None, learning: Optional[LearningStore] = None):
        self.trace_log = trace or TraceLog()
        self.learning = learning or LearningStore()

    # 1. capture: raw text is preserved, never edited
    def capture(self, raw: str, source: str = "stt") -> Input:
        return Input(raw=raw, source=source)

    # 2. normalize: tokenise; detect tokens that are NOT known words (STT error suspects)
    def normalize(self, inp: Input, ctx: Context) -> list[str]:
        return inp.raw.split()

    # 3. retrieve only the context that matters
    def retrieve_context(self, ctx: Context) -> dict:
        recent = " ".join(ctx.recent_text[-5:])
        return {"terms": list(dict.fromkeys(ctx.user_terms)), "recent": recent, "goal": ctx.task_goal}

    # 4. candidate generation (per-token repair; keeps trailing particles)
    def generate_candidates(self, tokens: list[str], rc: dict) -> list[Interpretation]:
        raw = " ".join(tokens)
        cands = [Interpretation(raw, "original", 0.0, {"original": 1.0})]
        options: list[list[tuple[int, str, str, float, str]]] = []  # per token: (idx, new, term, sim, kind)
        for i, tok in enumerate(tokens):
            opts = []
            L = self.learning.get(tok)
            if L:
                opts.append((i, L.meant, L.meant, 1.0, "learned"))
            alt = qwerty_to_hangul(tok) if tok.isascii() and tok.isalpha() else hangul_to_qwerty(tok) if has_hangul(tok) else ""
            for term in rc["terms"]:                      # unit U-009/U-013: wrong keyboard layout (한영 전환 누락)
                if alt and alt != tok and alt.casefold() == term.casefold():
                    opts.append((i, term, term, 1.0, "repair"))
            for term in rc["terms"]:
                n = len(term)
                head, tail = tok[:n], tok[n:]
                if head == term:
                    continue  # already correct
                s = similarity(head, term)
                if s >= MIN_SIM and len(tok) >= n:
                    opts.append((i, term + tail, term, s, "repair"))
            options.append(opts)
        # single-token repairs (and one learned replacement) — avoids combinatorial guessing
        for opts in options:
            for (i, new, term, s, kind) in opts:
                toks = list(tokens)
                heard = toks[i]
                toks[i] = new
                it = Interpretation(" ".join(toks), kind, 0.0,
                                    {"sound": s}, [(heard, term)])
                cands.append(it)
        return cands

    # 5. compare against context / terms / past success / goal
    def compare(self, cands: list[Interpretation], rc: dict) -> list[Interpretation]:
        recent, goal = rc["recent"], rc["goal"]
        for c in cands:
            if c.kind == "original":
                # original is credible only if it contains no suspected-error token
                suspects = any(True for o in cands if o.kind != "original")
                c.score = 0.55 if suspects else 0.90
                c.evidence["suspects_exist"] = 1.0 if suspects else 0.0
                continue
            heard, meant = c.replaced[0]
            sound = c.evidence["sound"]
            ctx_hit = 1.0 if (meant in recent or (goal and meant in goal)) else 0.0
            learn = self.learning.strength(heard) if c.kind == "learned" else 0.0
            term_known = 1.0 if meant in rc["terms"] else 0.0
            c.evidence.update({"context": ctx_hit, "learned": learn, "term_known": term_known})
            c.score = min(1.0, 0.60 * sound + 0.25 * ctx_hit + 0.15 * term_known + 0.35 * learn)
            if c.kind == "learned":
                c.score = max(c.score, 0.5 + 0.45 * learn)
        return sorted(cands, key=lambda x: x.score, reverse=True)

    # 6. validate: drop duplicates and candidates identical to the original
    def validate(self, ranked: list[Interpretation], inp: Input) -> list[Interpretation]:
        seen, out = set(), []
        for c in ranked:
            if c.text in seen:
                continue
            if c.kind != "original" and c.text == inp.raw:
                continue
            seen.add(c.text)
            out.append(c)
        return out

    # 7. decide through the CONFIDENCE GATE
    def decide(self, ranked: list[Interpretation]) -> tuple[Decision, Optional[Interpretation], str]:
        top = ranked[0]
        if len(ranked) == 1 and top.kind == "original":
            return Decision.PASS_THROUGH, top, "no suspect tokens"
        second = ranked[1].score if len(ranked) > 1 else 0.0
        if top.kind == "original":
            return Decision.ASK, None, "original is doubtful but no repair is convincing"
        if top.score - second < MARGIN:
            return Decision.ASK, None, f"ambiguous: margin {top.score - second:.2f} < {MARGIN}"
        if top.score >= ACT_T:
            return Decision.ACT, top, f"high confidence {top.score:.2f}"
        if top.score >= VERIFY_T:
            return Decision.VERIFY, top, f"medium confidence {top.score:.2f}: confirm with context"
        return Decision.ASK, None, f"low confidence {top.score:.2f}: no guessing"

    # 8. execute only on ACT / PASS_THROUGH
    def execute(self, decision: Decision, chosen: Optional[Interpretation],
                action: Optional[Action]) -> Optional[Result]:
        if decision not in (Decision.ACT, Decision.PASS_THROUGH) or not (chosen and action):
            return None
        try:
            return Result(True, action.run(chosen.text))
        except Exception as e:  # recorded, not hidden
            return Result(False, error=repr(e))

    # 9. trace
    def trace(self, inp, ranked, chosen, decision, reason) -> Trace:
        t = Trace(inp.raw, [asdict(c) for c in ranked], chosen.text if chosen else None,
                  decision, reason)
        self.trace_log.append(t)
        return t

    def run(self, raw: str, ctx: Optional[Context] = None, action: Optional[Action] = None):
        ctx = ctx or Context()
        inp = self.capture(raw)
        tokens = self.normalize(inp, ctx)
        rc = self.retrieve_context(ctx)
        ranked = self.validate(self.compare(self.generate_candidates(tokens, rc), rc), inp)
        decision, chosen, reason = self.decide(ranked)
        result = self.execute(decision, chosen, action)
        tr = self.trace(inp, ranked, chosen, decision, reason)
        return {"input": inp, "decision": decision, "interpretation": chosen,
                "result": result, "trace": tr, "candidates": ranked}

    # LEARNING: only from user feedback on a TRACE (confirmed or corrected)
    def feedback(self, heard: str, meant: str, correct: bool = True) -> None:
        if correct:
            self.learning.confirm(heard, meant)
        else:
            self.learning.reject(heard)
