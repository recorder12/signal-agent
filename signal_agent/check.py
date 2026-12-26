"""Checks each connection and says what to fix. Never prints a key or address.

Run from GitHub: Actions > Check connections > Run workflow.
"""
from __future__ import annotations

import os
import sys

from .budget import Budget, MongoLedger
from .models import Claude, Gemini
from .pricing import HAIKU

ASK = ("Reply with JSON only.", 'Return {"ok": true}')


def check_mongo(uri: str):
    from pymongo import MongoClient
    db = MongoClient(uri, serverSelectionTimeoutMS=20000)["signal_agent"]
    db.checks.update_one({"_id": "connection"}, {"$inc": {"count": 1}}, upsert=True)
    if not db.checks.find_one({"_id": "connection"}):
        raise RuntimeError("write was not saved")
    return db


def mongo_hint(error: Exception) -> str:
    kind, text = type(error).__name__, str(error).lower()
    if "auth" in text:
        return "wrong database user or password in MONGODB_URI"
    if kind == "ServerSelectionTimeoutError":
        return "cannot reach the cluster: allow 0.0.0.0/0 under Network Access"
    if kind in ("InvalidURI", "ConfigurationError"):
        return "MONGODB_URI is not a valid address: special characters in the password must be URL-encoded"
    return kind


def model_hint(error: Exception, name: str) -> str:
    text = str(error)
    if "HTTP 402" in text or "prepay" in text.lower():
        return "the key works, but the prepaid balance is $0: buy credits in AI Studio"
    for code, hint in (("HTTP 401", f"{name} was not accepted: copy the key again"),
                       ("HTTP 403", f"{name} has no permission for this API"),
                       ("HTTP 404", "the model name was not found"),
                       ("HTTP 429", "rate limit reached: try again later")):
        if code in text:
            return hint
    if "credit balance" in text.lower():
        return "the key works, but the account has no credit"
    if "api key" in text.lower():
        return f"{name} was not accepted: copy the key again"
    return text[:80] if text.startswith("HTTP") else type(error).__name__


def main() -> int:
    failed, db = False, None

    def report(name: str, ok: bool, detail: str) -> None:
        nonlocal failed
        failed |= not ok
        print(f"{'OK  ' if ok else 'FAIL'} {name}: {detail}")

    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        report("MongoDB", False, "secret MONGODB_URI is missing")
    else:
        try:
            db = check_mongo(uri)
            report("MongoDB", True, "read and write work")
        except Exception as e:  # any driver error becomes a hint
            report("MongoDB", False, mongo_hint(e))

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        report("Gemini", False, "secret GEMINI_API_KEY is missing")
    elif db is None:
        report("Gemini", False, "not tried: the spending record needs MongoDB first")
    else:
        budget = Budget(MongoLedger(db.budget), provider="gemini")
        try:
            reply = Gemini(key, budget).ask(*ASK, 1024)
            report("Gemini", True, f"{reply.model} answered, ${reply.cost_usd:.6f}. This month: ${budget.spent():.4f}")
        except Exception as e:
            report("Gemini", False, model_hint(e, "GEMINI_API_KEY"))

    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        report("Claude", False, "secret ANTHROPIC_API_KEY is missing")
    elif db is None:
        report("Claude", False, "not tried: the spending record needs MongoDB first")
    else:
        budget = Budget(MongoLedger(db.budget))
        try:
            reply = Claude(key, HAIKU, budget).ask(*ASK, 1024)
            report("Claude", True, f"{reply.model} answered, ${reply.cost_usd:.6f}. This month: ${budget.spent():.4f}")
        except Exception as e:
            report("Claude", False, model_hint(e, "ANTHROPIC_API_KEY"))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
