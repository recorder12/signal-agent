"""Entry point: python -m signal_agent.run layer-1 | layer-3 | spread | shortage | companies | startups | follow | memo | picks | company-review | filings | funding | hiring | patents | report | load-history | load-patents | supervise | watch | admin"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import activity, admin, arxiv, companies, figures, filings, funding, hiring, layer_1, layer_3, memo, papers, patents, phrases, picks, profile, report, shortage, spread, startups, store, study, supervisor, tasks, uspto
from .budget import FULL, Budget, BudgetExceeded, MongoLedger, choose_mode, month_key
from .crosscheck import CrossChecker
from .models import Claude, Gemini, ModelError
from .pricing import GEMINI_LITE, HAIKU, NEON, OPUS, SONNET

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
            self.db = db
            # Each one asks the model that the owner chose for a task, if there is a choice.
            examples, by_claude, by_gemini = tasks.Examples(db.examples), lambda m: Claude(claude, m, self.claude), lambda m: Gemini(gemini, self.gemini, m)
            self.lite = tasks.Picked(by_gemini(GEMINI_LITE), by_gemini, examples=examples)
            self.haiku, self.sonnet = (tasks.Picked(by_claude(m), by_claude, examples=examples) for m in (HAIKU, SONNET))
            # The supervisor is a model that does none of the work it checks.
            self.opus = tasks.Picked(by_claude(OPUS), by_claude, examples=examples)
            self.neon = tasks.Picked(by_gemini(NEON), by_gemini, examples=examples)

    def save_usage(self) -> None:
        if self.ready:
            c, g = self.claude, self.gemini
            write("usage.json", {
                "month": month_key(),
                "claude": {"spent": round(c.spent(), 4), "cap": c.cap, "mode": choose_mode(c.spent(), c.cap)},
                "gemini": {"spent": round(g.spent(), 4), "cap": g.cap, "mode": "running" if g.spent() < g.cap * 0.98 else "stopped"},
                "tasks": tasks.costs(list(self.db.calls.find({}, {"_id": 0})))})


def calls_of(db, days: int, now: datetime) -> list[dict]:
    return list(db.calls.find({"at": {"$gte": (now - timedelta(days=days)).isoformat(timespec="seconds")}}, {"_id": 0}))


def need_database():
    db = store.connect()
    if db is None:
        raise SystemExit("MONGODB_URI is missing: this job keeps its data in the database")
    return db


def paper_store(db) -> dict:
    return {"recent": papers.RecentPapers(db.papers), "weeks": store.MongoDict(db.paper_weeks), "meta": store.MongoDict(db.paper_meta),
            "fields": store.MongoDict(db.paper_field_weeks)}


def patent_store(db) -> dict:
    return {"recent": papers.RecentPapers(db.patents), "weeks": store.MongoDict(db.patent_weeks), "meta": store.MongoDict(db.patent_meta),
            "fields": store.MongoDict(db.patent_field_weeks)}


def save_fields(made: dict[str, dict], folder: str = "fields") -> None:
    for old in (DATA / folder).glob("*.json"):
        old.unlink()
    for code, data in made.items():
        write(f"{folder}/{code}.json", data, None)


def run_layer_1() -> int:
    db = need_database()
    models, box, previous = Models(db), paper_store(db), read("layer_1.json")
    print("packed again:", box["weeks"].compact() + box["fields"].compact() + box["meta"].compact())
    if "categories" not in box["meta"]:
        box["meta"]["categories"] = arxiv.category_names()
    checker = CrossChecker(models.lite, models.haiku, models.sonnet if models.full else None,
                           cache=store.MongoDict(db.verdicts)) if models.ready else None
    result = layer_1.run(previous, **box, names=box["meta"]["categories"], model=models.lite if models.ready else None,
                         cache=store.MongoDict(db.keyword_names), checker=checker, save_fields=save_fields,
                         auditor=models.sonnet if models.ready else None, writer=models.haiku if models.ready else None)
    write("layer_1.json", result, None)
    write("activity.json", (activity.layer_1_events(previous, result) + (read("activity.json") or []))[:activity.KEEP])
    models.save_usage()
    state = result["sources"]["papers"]
    print(f"::notice title=Layer 1::Reasons: {result['audit']}")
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


def run_filings() -> int:
    db = need_database()
    models, previous = Models(db), read("filings.json")
    result = filings.run(previous, filings.MongoFilings(db), models.lite if models.ready else None, models.haiku if models.ready else None)
    write("filings.json", result)
    activity.append(DATA / "activity.json", activity.filing_events(previous, result))
    models.save_usage()
    state = result["sources"]["filings"]
    print(state["status"], state.get("message", ""), result["collected"], result["judged"])
    return 0 if state["status"] == "ok" else 1


def run_funding() -> int:
    db = need_database()
    models, previous = Models(db), read("funding.json")
    box = [store.MongoDict(c) for c in (db.raise_weeks, db.raise_meta, db.raise_notes)]
    result = funding.run(previous, *box, models.haiku if models.ready else None)
    write("funding.json", result, None)
    activity.append(DATA / "activity.json", activity.funding_events(previous, result))
    models.save_usage()
    state = result["sources"]["raises"]
    print(f"::notice title=Funding::{state['status']} {state.get('message', '')} {result['collected']} {result['looked_up']}")
    return 0 if state["status"] == "ok" else 1


def run_hiring() -> int:
    db, previous = need_database(), read("hiring.json")
    result = hiring.run(previous, store.MongoDict(db.hiring))
    write("hiring.json", result, None)
    activity.append(DATA / "activity.json", activity.hiring_events(previous, result))
    bad = {k: s["message"] for k, s in result["sources"].items() if s["status"] != "ok"}
    print(f"::notice title=Hiring::Postings through {(result['postings'] or {}).get('through')}, openings for {(result['openings'] or {}).get('month')}. Errors: {bad or 'none'}")
    return 1 if bad else 0


def run_spread() -> int:
    db = need_database()
    models, previous, meta = Models(db), read("spread.json"), store.MongoDict(db.community_meta)
    result = spread.run(previous, weeks=store.MongoDict(db.community_weeks), meta=meta, model=models.lite if models.ready else None, cache=store.MongoDict(db.keyword_names))
    result["backtest"] = study.published()
    write("spread.json", result, None)
    activity.append(DATA / "activity.json", activity.spread_events(previous, result))
    models.save_usage()
    bad = [f"{k}: {s['message']}" for k, s in result["sources"].items() if s["status"] != "ok"]
    silent = [f"{e['name']}: {e['message']}" for e in result["experts"] if e["status"] != "ok"]
    best = [(t["name"], t["score"], t["stage"], len(t["joined"])) for t in result.get("topics", [])[:12]]
    print(f"::notice title=Layer 2::Through {result.get('through')}. Weeks: {({k: s['weeks'] for k, s in result['sources'].items()})}. Best: {best}. Study passed: {(result['backtest'] or {}).get('passed')}")
    if bad or silent:
        print(f"::warning title=Layer 2 sources::{' | '.join(bad + silent)[:3000]}")
    # One forum that is down must not hold back the others. The site shows it, and the supervisor fails it.
    return 1 if len(bad) == len(result["sources"]) else 0


def run_shortage() -> int:
    db = need_database()
    models, previous = Models(db), read("shortage.json")
    model = {"lite": models.lite, "haiku": models.haiku, "sonnet": models.sonnet} if models.ready else {}
    result = shortage.run(previous, store.MongoDict(db.shortage), **model, known=shortage.from_layer_1(read("layer_1.json"), read("funding.json"), read("patents.json")))
    write("shortage.json", result, None)
    activity.append(DATA / "activity.json", activity.shortage_events(previous, result))
    models.save_usage()
    bad = {k: s["message"] for k, s in result["sources"].items() if s["status"] != "ok"}
    print(f"::notice title=Layer 4::{len(result['bottlenecks'])} listed. Numbers {result['numbers']}. Filings {result['filings']}. News {result['news']}. Looked up {result['looked_up']}. {result['note']} Errors: {bad or 'none'}")
    print("::notice title=Shortages::" + " | ".join(f"{b['name']} {'+'.join(b['places'])} {b['way']} n{len(b['numbers'])} c{b['said_by']} r{len(b['news'])}" for b in result["bottlenecks"]))
    # One source that is down must not hold back the others. The site shows it, and the supervisor fails it.
    return 1 if len(bad) == len(result["sources"]) else 0


def run_patents() -> int:
    db = need_database()
    models, box, previous = Models(db), patent_store(db), read("patents.json")
    names = (box["meta"]["categories"] if "categories" in box["meta"] else {}) | patents.OWN_NAMES
    result = patents.run(previous, **box, names=names, paper_weeks=store.MongoDict(db.paper_weeks), model=models.lite if models.ready else None,
                         cache=store.MongoDict(db.keyword_names), save_fields=lambda made: save_fields(made, "patent_fields"))
    write("patents.json", result, None)
    activity.append(DATA / "activity.json", activity.patent_events(previous, result))
    models.save_usage()
    state = result["sources"]["patents"]
    print(f"::notice title=Patents::{state['status']} {state.get('message', '')} through {result.get('through')}, {result['added']} read. {result.get('note', '')}")
    return 0 if state["status"] == "ok" else 1


def run_load_patents() -> int:
    db = need_database()
    box = patent_store(db)
    box["meta"]["categories"] = uspto.class_names()
    done = patents.load(datetime.now(timezone.utc).date(), Path(os.environ.get("RAW_DIR", "/tmp/patents")), box)
    s = db.command("dbStats")
    print(f"::notice title=Load patents::{'Finished' if done else 'Stopped, run again'}. {box['meta']['state'].get('papers') if 'state' in box['meta'] else 0} applications. Database {(s['dataSize'] + s['indexSize']) / 1e6:.0f} MB")
    return 0 if done else 1


def run_filing_keywords() -> int:
    try:
        done = filings.change_topic(os.environ.get("ACTION", "add"), os.environ.get("GROUP", ""), os.environ.get("KEYWORDS", ""))
    except ValueError as e:
        print(f"::error title=Filing keywords::{e}")
        return 1
    print(f"::notice title=Filing keywords::{done}")
    return 0


def run_report() -> int:
    db = need_database()
    models, first = Models(db), read("layer_1.json")
    if not first or not first.get("papers"):
        raise SystemExit("Layer 1 has no data yet, so there is nothing to report")
    if not models.ready:
        raise SystemExit("A model key is missing")
    third, raised, hired, patented, spreading, short = (read(f"{n}.json") for n in ("layer_3", "funding", "hiring", "patents", "spread", "shortage"))
    facts = report.facts(first, third, read("filings.json"), raised, hired, patented, spreading, short, read("companies.json"))
    before = [json.loads(p.read_text()) for p in sorted((DATA / "report_facts").glob("*.json"))]
    before = [f for f in before if f["week_through"] < facts["week_through"]]
    last = max(before, key=lambda f: f["week_through"]) if before else None
    charts = figures.build(first, raised, hired, patented, third, spreading, short)
    changed = report.changes(facts, last)
    try:
        writer = models.sonnet if models.full else models.haiku
        result = report.write(facts | {"changes": changed}, writer, models.lite, models.haiku)
        result["figures"] = charts
        for c in result["chapters"]:
            c["figures"] = [f["id"] for f in charts if f["layer"] == c["layer"]]
        result["ko"] = report.korean(result, models.haiku)
    except ModelError as e:
        print(f"::error title=Weekly report::{e}")
        return 1
    finally:
        models.save_usage()
    result["id"] = report.new_id(result["id"], {p.stem for p in (DATA / "reports").glob("*.json")})
    saved = facts | {"changes": {str(k): v for k, v in changed.items()}, "figures": charts}
    write(f"reports/{result['id']}.json", result, None)
    write(f"report_facts/{result['id']}.json", saved, None)
    for lang, end in (("en", ""), ("ko", "-ko")):
        report.pdf(result, ROOT / "web" / "public" / "reports" / f"signal-agent-{result['id']}{end}.pdf", lang)
    # A second copy outside the repository, so a report cannot be lost.
    db.reports.replace_one({"_id": result["id"]}, {"_id": result["id"], "report": json.dumps(result, ensure_ascii=False), "facts": json.dumps(saved, ensure_ascii=False)}, upsert=True)
    activity.append(DATA / "activity.json", activity.report_events(result))
    print(f"::notice title=Weekly report::{result['id']} {result['headline']} {result['check']} chapters {[c['layer'] for c in result['chapters']]} missing {result['missing']} companies {[c['name'] for c in result['companies']]} Korean {len(result['ko'])}")
    return 0


def run_companies() -> int:
    db = need_database()
    models, previous = Models(db), read("companies.json")
    result = companies.run(previous, filed=read("filings.json"), raised=read("funding.json"), patented=read("patents.json"), spreading=read("spread.json"), short=read("shortage.json"),
                           model=models.haiku if models.ready else None, cache=store.MongoDict(db.companies))
    write("companies.json", result, None)
    activity.append(DATA / "activity.json", activity.company_events(previous, result))
    models.save_usage()
    source = next((s for s in result["sources"].values() if s["status"] != "ok"), result["sources"]["listed"])
    print(f"::notice title=Listed outside the US::{[(c['name'], c['ticker']) for c in result['companies'] if c.get('exchange')]}. No listing found: {[c['name'] for c in result['companies'] if not c['listed']]}")
    print(f"::notice title=Companies::{len(result['companies'])} companies from {result['signals']} signals. Named by independent layers: {[(c['name'], c['layers']) for c in result['companies'] if c['apart'] > 1][:20]}. Error: {source.get('message', 'none')}")
    return 0


def startup_pool(db, today) -> tuple[list[dict], dict, store.MongoDict]:
    """Every startup in order, the state of the lists, and the box with what is remembered between runs."""
    weeks, box, firms = store.MongoDict(db.raise_weeks), store.MongoDict(db.startup_lists), read("companies.json") or {"companies": []}
    keys = sorted(d["_id"] for d in db.raise_weeks.find({}, {"_id": 1}))[-startups.WEEKS:]
    counts: dict[str, int] = {}
    for d in db.patents.aggregate([{"$match": {"who": {"$exists": True}}}, {"$group": {"_id": "$who", "n": {"$sum": 1}}}]):
        counts[companies.plain(d["_id"])] = counts.get(companies.plain(d["_id"]), 0) + d["n"]
    # A raise stands in the same SEC form that this list starts from, so it is not a second sign.
    named = {companies.plain(c["name"]): sorted({s["layer"] for s in c["signals"] if s["kind"] not in ("Raise", "New company")}) for c in firms["companies"]}
    known = store.MongoDict(db.companies)
    listed = {int(k) for k in known["listed"]} if "listed" in known else set()
    topics = startups.themes(read("layer_1.json"), read("spread.json"), read("patents.json"), read("shortage.json"))
    rows, state = startups.collect(box["state"] if "state" in box else {}, {k: weeks[k] for k in keys}, box, counts, {k: v for k, v in named.items() if v}, topics, listed,
                                   {companies.plain(n) for n in companies.review()["hidden"]}, today)
    # What the web told about companies that were only a name. A public list that describes them wins.
    told = box["described"] if "described" in box else {}
    for f in rows:
        f["does"] = f["does"] or told.get(f["id"], "")
    return rows, state, box


def run_startups() -> int:
    db, now = need_database(), datetime.now(timezone.utc)
    models, today, previous = Models(db), now.date(), read("startups.json")
    firms, sources, box = startup_pool(db, today)
    profiles, state, chosen = store.MongoDict(db.startups), box["state"] if "state" in box else {}, startups.choices()
    names = {tasks.task_name(tasks.load_prompt(t)): t for t in tasks.TASKS}
    month = [c for c in calls_of(db, 32, now) if c["at"][:7] == month_key(now)]
    limit = int(os.environ.get("RESEARCH", "") or profile.RESEARCH_A_RUN)
    did = profile.run(firms, profiles, state, chosen, startups.find, startups.by_hand, models.haiku if models.ready else None, models.lite if models.ready else None,
                      profile.spent(month, names), models.claude if models.ready else None, today, research_limit=limit,
                      picked={x["company"]: r["id"][:10] for r in sorted(all_picks(), key=lambda r: r["id"]) for x in r["picks"]})
    box["state"] = state
    kept, by_id, pages = {d["_id"] for d in db.startups.find({}, {"_id": 1})}, {f["id"]: f for f in firms}, {}
    hidden = {companies.plain(n) for n in companies.review()["hidden"]}
    for i in sorted(kept):
        p, mine = profile.tidy(profiles[i]), state["followed"].get(i)
        # A page needs proof that it speaks about the right firm. The owner's own choice is shown with a warning.
        if (p["same"] and profile.known_enough(p) or mine and mine["by"] == "owner") and companies.plain(p["name"]) not in hidden:
            pages[i] = profile.public(p, by_id.get(i), mine)
    folder = DATA / "startup"
    folder.mkdir(exist_ok=True)
    for old in folder.glob("*.json"):
        if old.stem not in pages:
            old.unlink()
    for i, page in pages.items():
        write(f"startup/{i}.json", page, None)
    rows = [startups.row(f, pages.get(f["id"]), state["followed"].get(f["id"])) for f in firms]
    result = {"run_at": now.isoformat(timespec="seconds"), "sources": sources, "count": startups.count(rows), "slots": profile.SLOTS, "did": did,
              "followed": [{"id": i, "name": pages[i]["name"] if i in pages else i, "page": i in pages} | x for i, x in sorted(state["followed"].items())], "companies": rows}
    write("startups.json", result, None)
    activity.append(DATA / "activity.json", activity.startup_events(previous, result))
    models.save_usage()
    bad = {k: s["message"] for k, s in sources.items() if s["status"] != "ok"}
    print(f"::notice title=Startups::{result['count']}. Followed {len(state['followed'])} of {profile.SLOTS}. Errors: {bad or 'none'}")
    print(f"::notice title=Research::{ {k: v for k, v in did.items() if k != 'news'} }. News: {[(n['name'], n['date'], n['title']) for n in did['news']][:12]}")
    print("::notice title=Checks::" + " | ".join(f"{p['name']}: {(p['stage'] or {}).get('name')}, {p['check']['kept']} of {p['check']['rows']}, closed {p['check']['closed']}, same: {p['same'][:60]}" for p in list(pages.values())[-14:]))
    return 1 if len(bad) == len(sources) else 0


def run_follow() -> int:
    try:
        done = startups.change_follow(os.environ.get("ACTION", ""), os.environ.get("COMPANIES", ""))
    except ValueError as e:
        print(f"::error title=Follow::{e}")
        return 1
    print(f"::notice title=Follow::{done}")
    return 0


def run_memo() -> int:
    """Writes, publishes or withdraws a memo. This log is public and a memo is private, so only numbers may be printed here."""
    db, now = need_database(), datetime.now(timezone.utc)
    ask = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()).get("inputs") or {}
    action, name, request = ask.get("action") or "write", (ask.get("company") or "").strip()[:160], (ask.get("request") or "").strip()[:40]
    if action in ("publish", "withdraw"):
        found = db.memos.find_one({"_id": name, "status": "done"})
        if not found:
            print("::error title=Memo::There is no such memo")
            return 1
        path = DATA / "memos" / f"{name}.json"
        if action == "publish":
            write(f"memos/{name}.json", json.loads(found["memo"]), None)
        elif path.exists():
            path.unlink()
        db.memos.update_one({"_id": name}, {"$set": {"public": action == "publish"}})
        return 0
    if action != "write" or not name:
        print("::error title=Memo::Choose what to do, and give a company")
        return 1
    key = request or f"{now:%Y%m%d%H%M%S}"
    note = lambda **k: db.memos.update_one({"_id": f"request:{key}"}, {"$set": {"request": key, "at": now.isoformat(timespec="seconds"), **k}}, upsert=True)
    note(status="writing", asked=name, message="Reading what is known")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            models, today = Models(db), now.date()
            if not models.ready:
                raise ModelError("A model key is missing")
            box, profiles = store.MongoDict(db.startup_lists), store.MongoDict(db.startups)
            firms, _, box = startup_pool(db, today)
            firm = startups.find(firms, name) or startups.by_hand(name)
            if firm["id"] not in profiles:
                note(status="writing", message="Researching the company first")
                fresh = profile.research(firm, models.haiku, models.lite, today)
                if not fresh["found"]:
                    raise ModelError("No page was found that is surely about this company. Give its name and website, such as: Name | https://website")
                fresh["looked"] = today.isoformat()
                profile.merge(fresh, profile.from_forms(fresh | {"at": "2000-01-01"}, firm), [], today)
                profiles[firm["id"]] = fresh
            note(status="writing", message="Looking for evidence, then the two partners write")
            made = memo.write(profile.tidy(profiles[firm["id"]]), firm, models.sonnet if models.full else models.haiku, models.opus, models.neon, models.lite, models.haiku, now, team=picks.TEAM)
            made["id"] = memo.new_id(firm["id"], today, {d["_id"] for d in db.memos.find({}, {"_id": 1})})
            db.memos.insert_one({"_id": made["id"], "company": firm["id"], "name": made["name"], "at": made["written_at"], "status": "done", "public": False, "stances": [x["final"]["stance"] for x in made["partners"]],
                                 "memo": json.dumps(made, ensure_ascii=False)})
            note(status="done", message="Written", memo=made["id"])
    except Exception as e:  # The reason may hold a name, so it goes to the owner and not into the log.
        note(status="failed", message=f"{type(e).__name__}: {str(e)[:400]}")
        print(f"::error title=Memo::It could not be written ({type(e).__name__}). The owner sees the reason on the site.")
        return 1
    c = made["check"]
    print(f"::notice title=Memo::Written. {len(made['facts'])} facts, {c['facts_kept']} of {c['facts_found']} new ones kept, {c['removed']} of {c['sentences']} sentences removed, {len(made['ko'])} texts in Korean, stances agree: {made['agree']}")
    return 0


def all_picks() -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((DATA / "picks").glob("*.json"), reverse=True)]


def run_picks() -> int:
    """The weekly report of the two analysts. The owner chose that it and its memos are public at once."""
    db, now = need_database(), datetime.now(timezone.utc)
    models, today, first = Models(db), now.date(), read("layer_1.json")
    if not models.ready or not first or not first.get("papers"):
        print("::error title=AI's Picks::A model key or the data of Layer 1 is missing")
        return 1
    last = next((r["written_at"] for r in all_picks()), "")
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and last > (now - timedelta(days=4)).isoformat():
        print(f"::notice title=AI's Picks::The last report is from {last[:10]}, so the next one comes in a week")
        return 0
    start, start_gemini = models.claude.spent(), models.gemini.spent()
    month = sum(d.get("cost", {}).get("claude", 0) for d in db.picks.find({"at": {"$gte": f"{today:%Y-%m}-01"}}, {"cost": 1}))
    if month >= picks.MONTH_USD or start + picks.RUN_USD / 2 > models.claude.cap * picks.LAST:
        print(f"::error title=AI's Picks::The money for picks is used this month (${month:.2f} of ${picks.MONTH_USD:.0f}, and ${start:.2f} of ${models.claude.cap:.0f} for Claude in all)")
        return 1
    room = lambda: models.claude.spent() - start + picks.ONE_MEMO <= min(picks.RUN_USD, picks.MONTH_USD - month) and models.claude.spent() + picks.ONE_MEMO <= models.claude.cap * picks.LAST
    third, filed, raised, hired, patented, spreading, short = (read(f"{n}.json") for n in ("layer_3", "filings", "funding", "hiring", "patents", "spread", "shortage"))
    data = report.facts(first, third, filed, raised, hired, patented, spreading, short, read("companies.json"))
    firms, _, box = startup_pool(db, today)
    profiles, before = store.MongoDict(db.startups), all_picks()

    kept = store.MongoDict(db.picks_work)
    for d in [d["_id"] for d in db.picks_work.find({"_id": {"$not": {"$regex": f"^{today}"}}}, {"_id": 1})]:
        db.picks_work.delete_one({"_id": d})

    class Work:
        """Steps that are paid for, kept for one day."""
        def __contains__(self, k): return f"{today}:{k}" in kept
        def __getitem__(self, k): return kept[f"{today}:{k}"]
        def __setitem__(self, k, v): kept[f"{today}:{k}"] = v
    work = Work()

    def remember(told: dict[str, str]) -> None:
        box["described"] = (box["described"] if "described" in box else {}) | told

    def study(f: dict) -> dict:
        if f["id"] in profiles:
            return profile.tidy(profiles[f["id"]])
        page = profile.research(f, models.haiku, models.lite, today)
        if page["found"]:
            page["looked"] = today.isoformat()
            profile.merge(page, profile.from_forms(page | {"at": "2000-01-01"}, f), [], today)
            page = profile.tidy(page)
            profiles[f["id"]] = page
        return page

    def write_memo(page: dict, f: dict, who: dict, pick: dict) -> dict:
        made = memo.write(page, f, models.haiku, models.opus, models.neon, models.lite, models.haiku, now, team=picks.TEAM, public=True)
        made["id"] = memo.new_id(f["id"], today, {d["_id"] for d in db.memos.find({}, {"_id": 1})})
        made["pick"] = {"by": who["name"], "sector": pick["sector"]}
        db.memos.insert_one({"_id": made["id"], "company": f["id"], "name": made["name"], "at": made["written_at"], "status": "done", "public": True, "picked": True, "stances": [x["final"]["stance"] for x in made["partners"]], "memo": json.dumps(made, ensure_ascii=False)})
        write(f"memos/{made['id']}.json", made, None)
        write(f"startup/{f['id']}.json", profile.public(page, f if f["raises"] or f["yc"] else None, {"since": today.isoformat(), "by": "analyst"}), None)
        return picks.brief(made)
    try:
        found = picks.research({"monet": models.opus, "seurat": models.neon, "search": models.haiku, "check": models.lite}, data, firms, profiles, before, today, remember=remember, work=work)
        done, dropped, stopped = picks.bring([(a["id"], o) for a in found["analysts"] for o in a["order"]], study, write_memo, room)
        result = picks.finish(found, done, dropped, stopped, data["week_through"], models.haiku, now, {r["id"] for r in before})
    except (ModelError, BudgetExceeded, ValueError, KeyError, TypeError) as e:
        print(f"::error title=AI's Picks::{type(e).__name__}: {str(e)[:300]}")
        return 1
    finally:
        models.save_usage()
    cost = {"claude": round(models.claude.spent() - start, 3), "gemini": round(models.gemini.spent() - start_gemini, 3)}
    write(f"picks/{result['id']}.json", result, None)
    # A second copy outside the repository, so a report cannot be lost.
    db.picks.replace_one({"_id": result["id"]}, {"_id": result["id"], "at": result["written_at"], "cost": cost, "report": json.dumps(result, ensure_ascii=False)}, upsert=True)
    db.picks_work.delete_many({})  # a second report on the same day starts anew
    activity.append(DATA / "activity.json", activity.pick_events(result))
    print(f"::notice title=AI's Picks::{result['id']} cost {cost}. " + " ".join(f"{a['name']}: {a['headline']} {[(s['name'], len(s['why']), len(s['companies'])) for s in a['sectors']]} looked at {a['looked_at']}." for a in result["analysts"]))
    print(f"::notice title=Memos::{[(p['by'], p['also'], p['name'], [v['final'] for v in p['views']]) for p in done]}. Not brought: {[(d['by'], d['name'], d['why']) for d in dropped]}. {stopped} Described: {result['described']}. Removed: {result['check']}. Korean: {len(result['ko'])} of {len(picks.words(result))}")
    return 0 if done else 1


def run_company_review() -> int:
    try:
        done = companies.change_review(os.environ.get("ACTION", ""), os.environ.get("COMPANIES", ""))
    except ValueError as e:
        print(f"::error title=Company review::{e}")
        return 1
    # The choice is applied to the published list at once. A company that is shown again comes back with the next run.
    data = read("companies.json")
    if data:
        write("companies.json", data | {"companies": companies.choose(data["companies"], companies.review())}, None)
    print(f"::notice title=Company review::{done}")
    return 0


def run_load_history() -> int:
    box = paper_store(need_database())
    box["meta"]["categories"] = arxiv.category_names()
    done = papers.load_history(datetime.now(timezone.utc).date(), Path(os.environ.get("RAW_DIR", "/tmp/arxiv")), **box,
                               years=int(os.environ.get("YEARS", "3")))
    return 0 if done else 1


def run_admin() -> int:
    """One change or test from the Admin page. The answer is a file that the page reads."""
    ask = {k: os.environ.get(k.upper(), "").strip() for k in ("action", "name", "provider", "model", "sha", "request")}
    text, out, now = os.environ.get("TEXT", ""), {"ok": False, "message": ""}, datetime.now(timezone.utc)
    try:
        if ask["action"] in ("test", "apply"):
            db = need_database()
            tested = store.MongoDict(db.prompt_tests)
        if ask["action"] == "test":
            keys = {"claude": os.environ.get("ANTHROPIC_API_KEY", "").strip(), "gemini": os.environ.get("GEMINI_API_KEY", "").strip()}
            budgets, chosen = {p: Budget(MongoLedger(db.budget), provider=p, purpose="test") for p in keys}, tasks.choices().get(ask["name"], {})

            def model_for(provider: str, wanted: str | None, then: str | None):
                model = wanted or chosen.get(provider, {}).get("model") or then or tasks.TASKS[ask["name"]].get("models", {}).get(provider) or {"claude": HAIKU, "gemini": GEMINI_LITE}[provider]
                if wanted and wanted not in tasks.TASKS[ask["name"]].get(provider, []):
                    raise ValueError("This model is not offered for the task")
                return Claude(keys["claude"], model, budgets["claude"]) if provider == "claude" else Gemini(keys["gemini"], budgets["gemini"], model)
            out = admin.test(ask["name"], text, tasks.Examples(db.examples), model_for, {ask["provider"]: ask["model"]} if ask["model"] else None)
            tested[f"{ask['name']}:{out['digest']}"] = {"ok": out["ok"], "at": now.isoformat(timespec="seconds")}
        elif ask["action"] == "apply":
            out = {"ok": True, "message": admin.apply(ask["name"], text, tested)}
        elif ask["action"] == "model":
            out = {"ok": True, "message": admin.set_model(ask["name"], ask["provider"], ask["model"], now)}
        elif ask["action"] == "restore":
            out = {"ok": True, "message": admin.restore(ask["name"], ask["sha"])}
        else:
            raise ValueError("There is no such action")
    except ValueError as e:
        out = {"ok": False, "message": f"{str(e).rstrip('.')}."}
    Path(os.environ.get("RESULT", "/tmp/result.json")).write_text(json.dumps(out | {"action": ask["action"], "name": ask["name"], "at": now.isoformat(timespec="seconds")}, ensure_ascii=False))
    print(f"::notice title=Admin::{ask['action']} {ask['name']}: {out['message']}")
    return 0 if out["ok"] or ask["action"] == "test" else 1


def published() -> tuple[dict, dict | None, dict | None, dict | None]:
    first, third = read("layer_1.json"), read("layer_3.json")
    latest = max((json.loads(p.read_text()) for p in (DATA / "reports").glob("*.json")), key=lambda r: r["written_at"], default=None)
    filed, raised, hired = read("filings.json"), read("funding.json"), read("hiring.json")
    patented = read("patents.json")
    spreading = read("spread.json")
    short = read("shortage.json")
    firms = read("companies.json")
    young = read("startups.json")
    return {"Startups": young and young["run_at"], "Companies": firms and firms["run_at"], "Layer 4": short and short["run_at"], "Layer 2": spreading and spreading["run_at"], "Patents": patented and patented["run_at"], "Hiring": hired and hired["run_at"], "Funding": raised and raised["run_at"], "Filings": filed and filed["run_at"], "Layer 1": first and first["run_at"], "Layer 3": third and third["run_at"], "Weekly report": latest and latest["written_at"], "AI's Picks": next((r["written_at"] for r in all_picks()), None)}, first, third, latest


def ready_agents(db, first: dict | None) -> set[str]:
    if db is None:
        return set()
    # Filings need nothing but the database.
    always = {"Filings", "Funding", "Hiring", "Layer 2", "Layer 4", "Companies", "Startups"}
    pats = store.MongoDict(db.patent_meta)
    loaded = pats["state"] if "state" in pats else {}
    if loaded.get("rules") == phrases.rules() and loaded.get("words") == patents.patent_words.rules():
        always |= {"Patents"}
    meta = store.MongoDict(db.paper_meta)
    state = meta["state"] if "state" in meta else {}
    if state.get("rules") != phrases.rules() or "fields" not in meta:
        return always
    # The report waits until the site shows counts from the present history.
    return always | {"Layer 1"} | ({"Weekly report"} if first and first.get("history") == state["loaded"] else set())


def run_watch() -> int:
    """Starts agents that GitHub's schedule forgot. No model, and nothing is written."""
    now, github = datetime.now(timezone.utc), supervisor.from_environment()
    claims, first, _, _ = published()
    runs = {agent: github.runs(workflow) for agent, (workflow, _) in supervisor.AGENTS.items()}
    late = supervisor.overdue(now, runs, claims, ready_agents(store.connect(), first))
    for agent in late:
        github.start(supervisor.AGENTS[agent][0])
    print(f"::notice title=Watch::Started: {', '.join(late) or 'nothing, every agent is on time'}")
    return 0


def run_supervisor() -> int:
    now, github, db = datetime.now(timezone.utc), supervisor.from_environment(), store.connect()
    models, notes, previous = Models(db), supervisor.Notes(), read("supervisor.json")
    (claims, first, third, latest), log = published(), read("activity.json") or []
    # Read now, not after the slow checks: a report that is written in between is not on this copy of the site yet.
    kept = {d["_id"] for d in db.reports.find({}, {"_id": 1})} if db is not None else None

    late: list[str] = []
    try:
        runs = {agent: github.runs(workflow) for agent, (workflow, _) in supervisor.AGENTS.items()}
    except supervisor.SourceError as e:
        notes.add("GitHub", "Record of runs", supervisor.UNKNOWN, str(e)[:160])
    else:
        late = supervisor.check_runs(notes, now, runs, claims, ready_agents(db, first))
        supervisor.check_log(notes, log, runs, now)

    if first and first.get("papers"):
        box = paper_store(db) if db is not None else None
        if box:
            box["recent"] = supervisor.Once(box["recent"])
        supervisor.check_layer_1(notes, first, box)
        if box:
            supervisor.check_fields(notes, first, [json.loads(p.read_text()) for p in sorted((DATA / "fields").glob("*.json"))], box["recent"])
        calls = None
        if db is not None:
            calls = calls_of(db, 45, now)
        # The model audit costs money, so the same reasons are read once. New reasons or new rules are read again.
        reasons = supervisor.reasons_key(first["checked"])
        audited = (previous or {}).get("audited") == reasons
        supervisor.check_verdicts(notes, first, calls, models.opus if models.ready and models.full and not audited else None)
        if audited:
            notes.rows += [r for r in previous["checks"] if r["check"] == "Reasons fit the evidence"]
    if third:
        supervisor.check_layer_3(notes, third)
    filed = read("filings.json")
    supervisor.check_filings(notes, filed)
    raised = read("funding.json")
    supervisor.check_funding(notes, raised, store.MongoDict(db.raise_weeks) if db is not None else None)
    hired = read("hiring.json")
    supervisor.check_hiring(notes, hired)
    patented = read("patents.json")
    supervisor.check_patents(notes, patented, patent_store(db) if db is not None else None)
    spreading = read("spread.json")
    supervisor.check_spread(notes, spreading)
    short = read("shortage.json")
    supervisor.check_shortage(notes, short)
    supervisor.check_companies(notes, read("companies.json"), [filed, raised, patented, spreading, short])
    supervisor.check_startups(notes, read("startups.json"), {p.stem: json.loads(p.read_text()) for p in (DATA / "startup").glob("*.json")}, store.MongoDict(db.startups) if db is not None else None)
    supervisor.check_memos(notes, list(db.memos.find({"status": "done", "company": {"$exists": True}}, {"memo": 0})) if db is not None else None, calls_of(db, 62, now) if db is not None else None, {p.stem for p in (DATA / "memos").glob("*.json")})
    supervisor.check_picks(notes, all_picks(), {d["_id"] for d in db.picks.find({}, {"_id": 1})} if db is not None else None, calls_of(db, 62, now) if db is not None else None, read("startups.json"))
    supervisor.check_reports_saved(notes, {p.stem for p in (DATA / "reports").glob("*.json")}, kept)
    space = supervisor.check_space(notes, db.command("dbStats"), {c: db.command("collStats", c) for c in db.list_collection_names()}) if db is not None else None
    facts = report.facts(first, third, filed, raised, hired, patented, spreading, short, read("companies.json")) if first and first.get("papers") else None
    supervisor.check_report(notes, latest, facts, ROOT / "web" / "public" / "reports" / f"signal-agent-{latest['id']}.pdf" if latest else None,
                            read(f"report_facts/{latest['id']}.json") if latest else None, [at for name, at in claims.items() if at and name not in ("Weekly report", "AI's Picks")],
                            figures.build(first, raised, hired, patented, third, spreading, short) if first and first.get("papers") else None)
    if db is not None and read("usage.json"):
        supervisor.check_spending(notes, read("usage.json"), MongoLedger(db.budget), month_key())

    supervisor.check_choices(notes, tasks.CHOICES.read_text(), calls_of(db, 45, now) if db is not None else None)
    # The daily verdict is Haiku's. Opus reads everything once a week, which saves about $10 a month for research on startups.
    weekly = not any((h.get("by") or "").startswith("claude-opus") and supervisor.when(h["at"]) > now - timedelta(days=6, hours=20) for h in (previous or {}).get("history", []))
    decision = supervisor.verdict(notes, supervisor.claims_for(first, third, latest, log, previous, filed, raised, hired, patented, spreading, short, read("startups.json")),
                                  (models.opus if models.full and weekly else models.haiku) if models.ready else None)
    # Claude can order a new run of an agent that has published before. Each agent restarts once a day at most.
    ordered = [o["agent"] for o in decision["orders"] if claims.get(o["agent"]) and o["agent"] not in ("Weekly report", "AI's Picks")]  # A report is a dated record, not rewritten when numbers move.
    restarted = supervisor.restart(list(dict.fromkeys(late + ordered)), github, previous, now)
    result = supervisor.summary(notes, now, previous, restarted, decision)
    if any(r["check"] == "Reasons fit the evidence" and r["status"] in (supervisor.PASS, supervisor.FAIL) for r in notes.rows):
        result["audited"] = reasons
    result["space"] = space
    write("supervisor.json", result)
    for r in notes.rows:
        line = f"{r['agent']} | {r['check']} | {r['detail']}"
        print(f"::error title=Supervisor::{line}" if r["status"] == supervisor.FAIL else f"{r['status']:8}{line}")
    print(f"::notice title=Claude::{decision['by']}: {decision['verdict']}. {decision['summary']} Findings: {decision['findings']} Orders: {decision['orders']}")
    print(f"::notice title=Slowest checks (seconds)::{sorted(notes.slow, reverse=True)[:6]}")
    print(f"::notice title=Supervisor::{result['pass']} passed, {result['fail']} failed, {result['unknown']} could not be checked, {result['waiting']} waiting. Restarted: {restarted}")
    return 0


JOBS = {"layer-1": run_layer_1, "layer-3": run_layer_3, "spread": run_spread, "shortage": run_shortage, "companies": run_companies, "startups": run_startups, "follow": run_follow, "memo": run_memo, "picks": run_picks, "company-review": run_company_review, "report": run_report, "filings": run_filings, "funding": run_funding, "hiring": run_hiring, "patents": run_patents, "load-patents": run_load_patents, "filing-keywords": run_filing_keywords, "load-history": run_load_history, "supervise": run_supervisor, "watch": run_watch, "admin": run_admin}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job", choices=list(JOBS))
    sys.exit(JOBS[parser.parse_args().job]())
