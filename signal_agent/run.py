"""Entry point: python -m signal_agent.run layer-1 | layer-3 | report | load-history"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import activity, arxiv, layer_1, layer_3, papers, report, store
from .budget import FULL, Budget, MongoLedger, choose_mode, month_key
from .crosscheck import CrossChecker
from .models import Claude, Gemini
from .pricing import HAIKU, SONNET

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"


def read(name: str):
    path = DATA / name
    return json.loads(path.read_text()) if path.exists() else None


def write(name: str, data, indent: int | None = 1) -> None:
    (DATA / name).parent.mkdir(parents=True, exist_ok=True)
    (DATA / name).write_text(json.dumps(data, indent=indent, ensure_ascii=False) + "\n")


class Models:
    """Both models behind their own monthly caps. Without the database there is no cap, so no model."""

    def __init__(self, db):
        gemini, claude = os.environ.get("GEMINI_API_KEY", "").strip(), os.environ.get("ANTHROPIC_API_KEY", "").strip()
        self.ready = db is not None and bool(gemini and claude)
        if self.ready:
            self.claude, self.gemini = (Budget(MongoLedger(db.budget), provider=p) for p in ("claude", "gemini"))
            self.full = choose_mode(self.claude.spent(), self.claude.cap) == FULL
            self.lite = Gemini(gemini, self.gemini)
            self.haiku, self.sonnet = Claude(claude, HAIKU, self.claude), Claude(claude, SONNET, self.claude)

    def save_usage(self) -> None:
        if self.ready:
            c, g = self.claude, self.gemini
            write("usage.json", {
                "month": month_key(),
                "claude": {"spent": round(c.spent(), 4), "cap": c.cap, "mode": choose_mode(c.spent(), c.cap)},
                "gemini": {"spent": round(g.spent(), 4), "cap": g.cap, "mode": "running" if g.spent() < g.cap * 0.98 else "stopped"}})


def need_database():
    db = store.connect()
    if db is None:
        raise SystemExit("MONGODB_URI is missing: this job keeps its data in the database")
    return db


def paper_store(db) -> dict:
    return {"recent": papers.RecentPapers(db.papers), "weeks": store.MongoDict(db.paper_weeks), "meta": store.MongoDict(db.paper_meta)}


def run_layer_1() -> int:
    db = need_database()
    models, box, previous = Models(db), paper_store(db), read("layer_1.json")
    if "categories" not in box["meta"]:
        box["meta"]["categories"] = arxiv.category_names()
    checker = CrossChecker(models.lite, models.haiku, models.sonnet if models.full else None,
                           cache=store.MongoDict(db.verdicts)) if models.ready else None
    result = layer_1.run(previous, **box, names=box["meta"]["categories"], model=models.lite if models.ready else None,
                         cache=store.MongoDict(db.keyword_names), checker=checker)
    write("layer_1.json", result, None)
    write("activity.json", (activity.layer_1_events(previous, result) + (read("activity.json") or []))[:activity.KEEP])
    models.save_usage()
    state = result["sources"]["papers"]
    print("papers", state["status"], state.get("message", ""), "added", result["added"])
    for r in result["checked"].values():
        print(r["name"], "|", r["tag"], "|", r["level"], "|", r["note"])
    return 0 if state["status"] == "ok" else 1


def run_layer_3() -> int:
    previous = read("layer_3.json")
    result = layer_3.run(previous)
    write("layer_3.json", result)
    activity.append(DATA / "activity.json", activity.layer_3_events(previous, result))
    db = store.connect()
    if db is not None:
        db.layer_runs.insert_one(dict(result))
    for name, source in result["sources"].items():
        print(name, source["status"], source.get("message", ""))
    return 0 if any(s["status"] == "ok" for s in result["sources"].values()) else 1


def run_report() -> int:
    models, first = Models(need_database()), read("layer_1.json")
    if not first or not first.get("papers"):
        raise SystemExit("Layer 1 has no data yet, so there is nothing to report")
    if not models.ready:
        raise SystemExit("A model key is missing")
    try:
        result = report.write(report.facts(first, read("layer_3.json")), models.sonnet if models.full else models.haiku, models.lite)
    finally:
        models.save_usage()
    write(f"reports/{result['id']}.json", result)
    report.pdf(result, ROOT / "web" / "public" / "reports" / f"signal-agent-{result['id']}.pdf")
    activity.append(DATA / "activity.json", activity.report_events(result))
    print(result["id"], result["headline"], result["check"])
    return 0


def run_load_history() -> int:
    box = paper_store(need_database())
    box["meta"]["categories"] = arxiv.category_names()
    done = papers.load_history(datetime.now(timezone.utc).date(), Path(os.environ.get("RAW_DIR", "/tmp/arxiv")), **box)
    return 0 if done else 1


JOBS = {"layer-1": run_layer_1, "layer-3": run_layer_3, "report": run_report, "load-history": run_load_history}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job", choices=list(JOBS))
    sys.exit(JOBS[parser.parse_args().job]())
