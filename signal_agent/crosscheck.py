"""Two models judge the same evidence without seeing each other's answer.

Code, not a model, decides whether they agree and whether a quote is real.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .budget import BudgetExceeded
from .models import ModelError

AGREED = "Agreed"
AGREED_AFTER_DEBATE = "Agreed after debate"
DISPUTED = "Disputed"
NOT_CROSS_CHECKED = "Not cross-checked"
NO_QUOTE = "No verified quote"
NO_RESULT = "No result"
NO_REASON = "No supported reason"  # set after the debate, when the written reason fails its check

STAGES = ("early", "spreading", "consensus", "fading")
PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


@dataclass
class Candidate:
    id: str
    theme: str
    evidence: list[dict]  # {"kind": "paper", "text": ..., "url": ...}


@dataclass
class Verdict:
    is_signal: bool
    stage: str
    quote: str
    reason: str
    quote_verified: bool = False


@dataclass
class Result:
    id: str
    theme: str
    tag: str
    final: Verdict | None
    opinions: dict[str, Verdict] = field(default_factory=dict)
    note: str = ""
    blind: dict[str, Verdict] = field(default_factory=dict)  # answers before either saw the other

    def to_dict(self) -> dict:
        return asdict(self)


def _normal(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip().casefold()


def quote_exists(quote: str, candidate: Candidate) -> bool:
    q = _normal(quote)
    return len(q) >= 12 and any(q in _normal(e["text"]) for e in candidate.evidence
                                if e["kind"] != "count")


def parse(text: str, candidates: list[Candidate]) -> dict[str, Verdict]:
    """Read a model's JSON. Anything malformed is dropped, never guessed."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ModelError("Reply was not valid JSON") from e
    rows = data.get("verdicts") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ModelError("Reply had no verdict list")
    known, found = {c.id: c for c in candidates}, {}
    for row in rows:
        if not isinstance(row, dict) or row.get("id") not in known:
            continue
        if not isinstance(row.get("is_signal"), bool) or row.get("stage") not in STAGES:
            continue
        quote = str(row.get("quote") or "")
        found[row["id"]] = Verdict(row["is_signal"], row["stage"], quote,
                                   str(row.get("reason") or ""),
                                   quote_exists(quote, known[row["id"]]))
    return found


def same_answer(a: Verdict, b: Verdict) -> bool:
    return a.is_signal == b.is_signal and (not a.is_signal or a.stage == b.stage)


def agree(a: Verdict, b: Verdict) -> bool:
    # A claimed signal needs a real quote from both sides.
    return same_answer(a, b) and (not a.is_signal or (a.quote_verified and b.quote_verified))


def _payload(candidates: list[Candidate]) -> str:
    """Counts go in their own field, so a model cannot mistake them for text to quote."""
    return json.dumps([{
        "id": c.id, "theme": c.theme,
        "measured_by_code": [e["text"] for e in c.evidence if e["kind"] == "count"],
        "evidence": [e for e in c.evidence if e["kind"] != "count"]} for c in candidates], ensure_ascii=False)


def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


class CrossChecker:
    def __init__(self, primary, second=None, judge=None, analyst_prompt: str | None = None,
                 debate_prompt: str | None = None, cache: dict | None = None):
        self.cache = {} if cache is None else cache
        self.primary, self.second, self.judge = primary, second, judge
        self.analyst_prompt = analyst_prompt or load_prompt("analyst")
        self.debate_prompt = debate_prompt or load_prompt("debate")

    def _judge_all(self, model, candidates: list[Candidate]) -> dict[str, Verdict]:
        """Ask only about evidence this model has not judged with this prompt."""
        keys = {c.id: self._key(model, c) for c in candidates}
        known = {c.id: Verdict(**self.cache[keys[c.id]]) for c in candidates if keys[c.id] in self.cache}
        new = [c for c in candidates if c.id not in known]
        if new:
            fresh = self._ask_all(model, new)
            self.cache.update({keys[i]: asdict(v) for i, v in fresh.items()})
            known.update(fresh)
        return known

    def _key(self, model, c: Candidate) -> str:
        text = json.dumps([getattr(model, "model", "?"), self.analyst_prompt, asdict(c)], sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()

    def _ask_all(self, model, candidates: list[Candidate]) -> dict[str, Verdict]:
        reply = model.ask(self.analyst_prompt, f"<evidence>\n{_payload(candidates)}\n</evidence>")
        return parse(reply.text, candidates)

    def _debate(self, model, open_items: list[Candidate], mine: dict, theirs: dict) -> dict[str, Verdict]:
        opinions = [{"id": c.id, "your_answer": asdict(mine[c.id]),
                     "other_answer": asdict(theirs[c.id])} for c in open_items]
        reply = model.ask(
            self.debate_prompt, f"<evidence>\n{_payload(open_items)}\n</evidence>\n\n"
            f"<opinions>\n{json.dumps(opinions, ensure_ascii=False)}\n</opinions>")
        return parse(reply.text, open_items)

    @staticmethod
    def _single(c: Candidate, verdict: Verdict | None, note: str, who: str = "primary") -> Result:
        if verdict is None:
            return Result(c.id, c.theme, NO_RESULT, None, note=f"The {who} model gave no usable answer")
        return Result(c.id, c.theme, NOT_CROSS_CHECKED, verdict, {who: verdict}, note)

    def run(self, candidates: list[Candidate]) -> list[Result]:
        if not candidates:
            return []
        try:
            first = self._judge_all(self.primary, candidates)
        except BudgetExceeded:
            if self.second is None:
                raise
            # Gemini's budget is used up, so Claude answers alone, inside its own cap.
            alone = self._judge_all(self.second, candidates)
            return [self._single(c, alone.get(c.id), "Gemini monthly budget reached", "second") for c in candidates]
        if self.second is None:
            return [self._single(c, first.get(c.id), "Second model not configured") for c in candidates]
        try:
            second = self._judge_all(self.second, candidates)
        except BudgetExceeded:
            return [self._single(c, first.get(c.id), "Monthly budget reached") for c in candidates]
        except ModelError as e:
            return [self._single(c, first.get(c.id), f"Second model failed: {e}") for c in candidates]

        results: dict[str, Result] = {}
        open_items: list[Candidate] = []
        for c in candidates:
            a, b = first.get(c.id), second.get(c.id)
            if a is None or b is None:
                results[c.id] = self._single(c, a, "Second model gave no usable answer")
            elif agree(a, b):
                both = {"primary": a, "second": b}
                results[c.id] = Result(c.id, c.theme, AGREED, a, both, blind=both)
            else:
                open_items.append(c)

        if open_items:
            note = ""
            a2, b2 = dict(first), dict(second)
            try:
                # Both see the round-one answers, so neither gets the last word.
                new_a = self._debate(self.primary, open_items, first, second)
                new_b = self._debate(self.second, open_items, second, first)
                a2.update(new_a)
                b2.update(new_b)
            except BudgetExceeded:
                note = "Monthly budget reached before the debate finished"
            except ModelError as e:
                note = f"Debate failed: {e}"
            disputed = []
            for c in open_items:
                opinions = {"primary": a2[c.id], "second": b2[c.id]}
                blind = {"primary": first[c.id], "second": second[c.id]}
                if not note and agree(a2[c.id], b2[c.id]):
                    results[c.id] = Result(c.id, c.theme, AGREED_AFTER_DEBATE, a2[c.id], opinions, blind=blind)
                elif not note and same_answer(a2[c.id], b2[c.id]):
                    # Not a dispute: the answers match, but a quote is not in the sources.
                    results[c.id] = Result(c.id, c.theme, NO_QUOTE, None, opinions,
                                           "Both models gave the same answer, but a quote was not found in the sources", blind)
                else:
                    results[c.id] = Result(c.id, c.theme, DISPUTED, None, opinions, note, blind)
                    disputed.append(c)
            self._add_judge(disputed, results)
        return [results[c.id] for c in candidates]

    def _add_judge(self, disputed: list[Candidate], results: dict[str, Result]) -> None:
        """A third opinion is shown next to the other two. It does not settle the dispute."""
        if not disputed or self.judge is None:
            return
        try:
            for cid, verdict in self._judge_all(self.judge, disputed).items():
                results[cid].opinions["judge"] = verdict
        except (BudgetExceeded, ModelError) as e:
            for c in disputed:
                results[c.id].note = (results[c.id].note + f" No third opinion: {e}").strip()


def signal_level(result: Result, candidate: Candidate) -> str:
    """Confirmed needs both checks: the models agree and three kinds of source show it."""
    if result.final is None or not result.final.is_signal or not result.final.quote_verified:
        return "Unconfirmed"
    kinds = len({e["kind"] for e in candidate.evidence} - {"count"})
    if kinds >= 3 and result.tag in (AGREED, AGREED_AFTER_DEBATE):
        return "Confirmed"
    return "Emerging" if kinds >= 2 else "Unconfirmed"
