"""Entry point: python -m signal_agent.run layer-1 | layer-3"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import activity, layer_1, layer_3, store
from .budget import FULL, Budget, MongoLedger, choose_mode, month_key
from .crosscheck import CrossChecker
from .models import Claude, Gemini
from .pricing import HAIKU, SONNET

DATA = Path(__file__).resolve().parent.parent / "web" / "data"


def write(name: str, data) -> None:
    (DATA / name).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def run_layer_1(previous: dict | None, db) -> dict:
    gemini_key, claude_key = os.environ.get("GEMINI_API_KEY", "").strip(), os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if db is None or not gemini_key or not claude_key:
        # Without the ledger there is no cap, so no model is called.
        print("Database or a model key is missing: collecting only")
        return layer_1.run(previous)
    claude, gemini = (Budget(MongoLedger(db.budget), provider=p) for p in ("claude", "gemini"))
    mode = choose_mode(claude.spent(), claude.cap)
    checker = CrossChecker(Gemini(gemini_key, gemini), Claude(claude_key, HAIKU, claude),
                           Claude(claude_key, SONNET, claude) if mode == FULL else None,
                           cache=store.MongoDict(db.verdicts))
    result = layer_1.run(previous, checker, store.MongoDict(db.phrase_weeks))
    write("usage.json", {
        "month": month_key(),
        "claude": {"spent": round(claude.spent(), 4), "cap": claude.cap, "mode": choose_mode(claude.spent(), claude.cap)},
        "gemini": {"spent": round(gemini.spent(), 4), "cap": gemini.cap,
                   "mode": "running" if gemini.spent() < gemini.cap * 0.98 else "stopped"}})
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("job", choices=["layer-1", "layer-3"])
    job = parser.parse_args().job
    path = DATA / f"{job.replace('-', '_')}.json"
    previous = json.loads(path.read_text()) if path.exists() else None
    db = store.connect()
    if job == "layer-1":
        result, events = run_layer_1(previous, db), activity.layer_1_events
    else:
        result, events = layer_3.run(previous), activity.layer_3_events
    write(path.name, result)
    activity.append(DATA / "activity.json", events(previous, result))
    if db is not None:
        db.layer_runs.insert_one(dict(result))
    for name, source in result["sources"].items():
        print(name, source["status"], source.get("message", ""))
    for cid, r in result.get("checked", {}).items():
        print(cid, "|", r["tag"], "|", r["level"], "|", r["note"])
    return 0 if any(s["status"] == "ok" for s in result["sources"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
