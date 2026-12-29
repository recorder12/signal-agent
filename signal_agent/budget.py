"""Hard monthly cap on paid model calls, one for Claude and one for Gemini.

The worst-case price of a call is reserved *before* the call is made. If the
reservation would pass the cap, the call never happens. After the call, the
reservation is replaced with the real cost.
"""
from __future__ import annotations

import calendar
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

CAPS_USD = {"claude": 25.0, "gemini": 20.0}  # the owner raised Claude's from 20 on December 28, 2026


class BudgetExceeded(Exception):
    pass


def month_key(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m")


def task_name(instructions: str) -> str:
    return instructions.strip().split("\n")[0][:80]


class Ledger(Protocol):
    def try_add(self, month: str, amount: float, cap: float) -> bool: ...
    def adjust(self, month: str, amount: float) -> None: ...
    def spent(self, month: str) -> float: ...


class FileLedger:
    """For local development. One process at a time."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _load(self) -> dict[str, float]:
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def _save(self, data: dict[str, float]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, self.path)

    def try_add(self, month: str, amount: float, cap: float) -> bool:
        data = self._load()
        if data.get(month, 0.0) + amount > cap:
            return False
        data[month] = data.get(month, 0.0) + amount
        self._save(data)
        return True

    def adjust(self, month: str, amount: float) -> None:
        data = self._load()
        data[month] = max(0.0, data.get(month, 0.0) + amount)
        self._save(data)

    def spent(self, month: str) -> float:
        return self._load().get(month, 0.0)


class MongoLedger:
    """Atomic across GitHub Actions and the Admin test runner."""

    def __init__(self, collection):
        self.c = collection

    def try_add(self, month: str, amount: float, cap: float) -> bool:
        self.c.update_one({"_id": month}, {"$setOnInsert": {"spent": 0.0}}, upsert=True)
        result = self.c.update_one(
            {"_id": month, "spent": {"$lte": cap - amount}}, {"$inc": {"spent": amount}}
        )
        return result.modified_count == 1

    def adjust(self, month: str, amount: float) -> None:
        self.c.update_one({"_id": month}, {"$inc": {"spent": amount}})

    def spent(self, month: str) -> float:
        doc = self.c.find_one({"_id": month})
        return float(doc["spent"]) if doc else 0.0

    def log(self, call: dict) -> None:
        self.c.database.calls.insert_one(call)


class Budget:
    def __init__(self, ledger: Ledger, cap: float | None = None,
                 clock: Callable[[], str] = month_key, provider: str = "claude", purpose: str = ""):
        self.ledger, self.cap, self.provider, self.purpose = ledger, CAPS_USD[provider] if cap is None else cap, provider, purpose
        # Each provider has its own line in the ledger, so the caps never mix.
        self.clock = lambda: f"{provider}:{clock()}"

    def reserve(self, amount: float) -> tuple[str, float]:
        month = self.clock()
        if amount < 0 or not self.ledger.try_add(month, amount, self.cap):
            raise BudgetExceeded(f"{month}: ${self.spent():.2f} of ${self.cap:.2f} used")
        return month, amount

    def settle(self, reservation: tuple[str, float], actual: float) -> None:
        month, reserved = reservation
        self.ledger.adjust(month, actual - reserved)

    def receipt(self, model: str, number: str, instructions: str, cost: float, tokens: tuple[int, int] = (0, 0), searches: int = 0) -> None:
        """Keeps the id the provider gave this call. The supervisor counts these, not what an agent says."""
        log = getattr(self.ledger, "log", None)
        if log:
            log({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "provider": self.provider, "model": model,
                 "receipt": number, "task": task_name(instructions), "cost_usd": cost, "tokens": list(tokens), "searches": searches}
                | ({"purpose": self.purpose} if self.purpose else {}))

    def release(self, reservation: tuple[str, float]) -> None:
        self.settle(reservation, 0.0)

    def spent(self) -> float:
        return self.ledger.spent(self.clock())


FULL, ECONOMY, GEMINI_ONLY = "full", "economy", "gemini_only"
ECONOMY_AT = 0.6


def choose_mode(spent: float, cap: float, now: datetime | None = None) -> str:
    """Move to cheaper models before the cap is reached, not after.

    full:        Haiku checks, Sonnet gives the third opinion
    economy:     Haiku checks, no third opinion
    gemini_only: results are tagged "Not cross-checked"
    """
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if spent >= cap * 0.98:
        return GEMINI_ONLY
    days = calendar.monthrange(now.year, now.month)[1]
    elapsed = now.day - 1 + now.hour / 24
    # The first days are too few to project a month from.
    on_pace_to_exceed = elapsed >= 5 and spent / elapsed * days > cap
    return ECONOMY if spent >= cap * ECONOMY_AT or on_pace_to_exceed else FULL
