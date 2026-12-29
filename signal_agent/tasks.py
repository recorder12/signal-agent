"""The AI tasks: which prompt, which model, what it costs, and real examples to test a new prompt with.

A task is one file in prompts/. The owner can choose its model in the Admin page. Without a choice the agent decides as before.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .budget import task_name
from .crosscheck import PROMPTS, load_prompt
from .pricing import PRICES, WEB_SEARCH_USD, cost_usd
from .store import pack, unpack

TASKS = {t["id"]: t for t in json.loads((Path(__file__).resolve().parent.parent / "web" / "lib" / "ai_tasks.json").read_text())}  # the site shows the same list
CHOICES = Path(__file__).with_name("models.json")
KEEP = 2               # examples of each task and provider
LONGEST = 400_000      # characters. A longer question is not kept.
DAYS = 30


def choices() -> dict:
    """{task: {provider: {"model", "since"}}}. A choice that is not allowed is ignored, never guessed."""
    raw = json.loads(CHOICES.read_text())
    return {t: {p: c for p, c in given.items() if c["model"] in TASKS[t].get(p, [])} for t, given in raw.items() if t in TASKS}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def names() -> dict[str, str]:
    return {load_prompt(t): t for t in TASKS}


class Examples:
    """The last real questions of a task with their answers, so a new prompt can be tried on the same ones."""

    def __init__(self, collection):
        self.c = collection

    def add(self, task: str, provider: str, example: dict) -> None:
        # Questions of these tasks hold titles that members of communities wrote, or a private memo. They are never stored,
        # because the answer of a test is a file that everyone can open.
        if TASKS[task].get("example") or TASKS[task].get("private") or len(example["content"]) > LONGEST:
            return
        self.c.update_one({"_id": f"{task}:{provider}"}, {"$push": {"rows": {"$each": [pack(example)], "$slice": -KEEP}}}, upsert=True)

    def get(self, task: str, provider: str) -> list[dict]:
        doc = self.c.find_one({"_id": f"{task}:{provider}"})
        return [unpack(r) for r in doc["rows"]] if doc else []


class Picked:
    """A model that knows the owner's choices. It asks the chosen model for a task, and else the one it was made with."""

    def __init__(self, base, make, chosen: dict | None = None, examples: Examples | None = None):
        self.base, self.model, self.budget, self.make = base, base.model, base.budget, make
        self.chosen, self.examples, self.names = choices() if chosen is None else chosen, examples, names()

    def _ask(self, kind: str, instructions: str, content: str, *more):
        task, provider = self.names.get(instructions), self.budget.provider
        choice = self.chosen.get(task, {}).get(provider)
        model = self.make(choice["model"]) if choice else self.base
        out = getattr(model, kind)(instructions, content, *more)
        reply = out[0] if kind == "search" else out
        if task and self.examples:
            try:
                self.examples.add(task, provider, {"kind": kind, "content": content, "more": list(more), "answer": reply.text, "model": reply.model, "prompt": digest(instructions),
                                                   "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            except Exception as e:  # An example is only a help. Losing one must not stop the work.
                print(f"The example of {task} was not kept: {type(e).__name__}")
        return out

    def ask(self, instructions: str, content: str, max_output_tokens: int = 4096):
        return self._ask("ask", instructions, content, max_output_tokens)

    def search(self, instructions: str, content: str, searches: int = 3, max_output_tokens: int = 2048):
        return self._ask("search", instructions, content, searches, max_output_tokens)


def _other(call: dict, model: str) -> float | None:
    """What the same call would have cost with another model."""
    if call.get("tokens"):
        return cost_usd(model, *call["tokens"]) + call.get("searches", 0) * WEB_SEARCH_USD
    # Older receipts hold no token counts, so the prices are compared.
    return call["cost_usd"] * PRICES[model][0][2] / PRICES[call["model"]][0][2] if call["model"] in PRICES else None


def costs(calls: list[dict], now: datetime | None = None) -> dict:
    """{task: {provider: calls and dollars of the last 30 days, and the price of the same calls with each model}}, from the receipts."""
    since = ((now or datetime.now(timezone.utc)) - timedelta(days=DAYS)).isoformat(timespec="seconds")
    first, out = {task_name(load_prompt(t)): t for t in TASKS}, {}
    for c in calls:
        task = first.get(c.get("task"))
        if not task or c["at"] < since or c.get("purpose"):
            continue
        box = out.setdefault(task, {}).setdefault(c["provider"], {"calls": 0, "usd": 0.0, "last": "", "with": {}, "_": {}})
        box["calls"] += 1
        box["usd"] += c["cost_usd"]
        if c["at"] >= box["last"]:
            box["last"], box["model"] = c["at"], c["model"]
        # A search costs the same with every model, so without token counts nothing can be said.
        if c.get("tokens") or not TASKS[task].get("search"):
            for m in TASKS[task].get(c["provider"], []):
                price = _other(c, m)
                if price is not None:
                    n, total = box["_"].get(m, (0, 0.0))
                    box["_"][m] = (n + 1, total + price)
    for providers in out.values():
        for box in providers.values():
            box["with"] = {m: round(total / n * box["calls"], 4) for m, (n, total) in box.pop("_").items()}
            box["usd"] = round(box["usd"], 4)
    return out


__all__ = ["CHOICES", "Examples", "PROMPTS", "Picked", "TASKS", "choices", "costs", "digest"]
