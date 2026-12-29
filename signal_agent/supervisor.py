"""The supervisor. It does not believe what the other agents say.

Every claim is compared with something the agent could not have written itself: GitHub's own
record of runs, the database, the original source, or the receipts of the model companies.
Code measures. Claude is the supervisor: it reads the measurements and the claims, gives the
verdict and the orders. It can add problems, but it cannot talk away one that code has proven.
"""
from __future__ import annotations

import csv
import io
import hashlib
import html
import json
import zipfile
import os
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import communities, companies, filings, hiring, layer_3, profile, report, shortage, startups, trends, uspto
from .budget import task_name
from .crosscheck import (AGREED, AGREED_AFTER_DEBATE, DISPUTED, NO_REASON, NO_RESULT, Candidate, Verdict, load_prompt, quote_exists,
                         same_answer)
from .phrases import STOP, fields_of
from .pricing import NEON, OPUS
from .tasks import TASKS
from .web import SourceError, fetch, fetch_start

PASS, FAIL, UNKNOWN, WAITING = "pass", "fail", "unknown", "waiting"
# How long an agent may be silent before it counts as missed. GitHub can start a run hours late.
AGENTS = {"Startups": ("startups.yml", timedelta(hours=26)), "Companies": ("companies.yml", timedelta(hours=26)), "Layer 4": ("shortage.yml", timedelta(hours=26)), "Layer 2": ("spread.yml", timedelta(hours=26)), "Patents": ("patents.yml", timedelta(hours=26)), "Hiring": ("hiring.yml", timedelta(hours=26)), "Funding": ("funding.yml", timedelta(hours=26)), "Filings": ("filings.yml", timedelta(hours=26)), "Layer 1": ("layer-1.yml", timedelta(hours=26)), "Layer 3": ("layer-3.yml", timedelta(days=8)),
          "Weekly report": ("report.yml", timedelta(days=8)), "AI's Picks": ("picks.yml", timedelta(days=8))}
BY_LAYER = {0: "Weekly report", 1: "Layer 1", 2: "Layer 2", 3: "Layer 3", 4: "Layer 4"}
SLACK = timedelta(minutes=2)


class GitHub:
    """GitHub's record of what ran. The agents cannot edit it."""

    def __init__(self, token: str, repository: str):
        self.token, self.base = token, f"https://api.github.com/repos/{repository}/actions/workflows"

    def _call(self, path: str, body: dict | None = None):
        request = urllib.request.Request(f"{self.base}/{path}", json.dumps(body).encode() if body else None, {
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json", "User-Agent": "Signal Agent"})
        try:
            with urllib.request.urlopen(request, timeout=30) as r:
                text = r.read()
        except OSError as e:
            raise SourceError(f"GitHub: {e}") from e
        return json.loads(text) if text else None

    def runs(self, workflow: str) -> list[dict]:
        rows = self._call(f"{workflow}/runs?per_page=50")["workflow_runs"]
        return [{"start": when(r["run_started_at"]), "end": when(r["updated_at"]), "result": r["conclusion"], "state": r["status"],
                 "url": r["html_url"]} for r in rows]

    def start(self, workflow: str) -> None:
        self._call(f"{workflow}/dispatches", {"ref": "main"})


def when(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def inside(at: datetime, runs: list[dict]) -> dict | None:
    return next((r for r in runs if r["start"] - SLACK <= at <= r["end"] + SLACK), None)


class Once:
    """The papers of a week, read once. The free database sends them slowly, and two checks need them."""

    def __init__(self, recent):
        self.recent, self.kept = recent, {}

    def week(self, week: str) -> list[dict]:
        if week not in self.kept:
            self.kept[week] = self.recent.week(week)
        return self.kept[week]


class Notes:
    def __init__(self):
        self.rows: list[dict] = []
        self.slow: list[tuple[int, str]] = []

    def add(self, agent: str, check: str, status: str, detail: str) -> None:
        self.rows.append({"agent": agent, "check": check, "status": status, "detail": detail})

    def test(self, agent: str, check: str, good: bool, detail: str) -> None:
        self.add(agent, check, PASS if good else FAIL, detail)

    def attempt(self, agent: str, check: str, job) -> None:
        """If the supervisor itself cannot look, the answer is "could not check", never "pass"."""
        began = time.monotonic()
        try:
            good, detail = job()
            self.test(agent, check, good, detail)
        except (SourceError, OSError, KeyError, ValueError, TypeError, ET.ParseError) as e:
            self.add(agent, check, UNKNOWN, f"Could not check: {type(e).__name__} {str(e)[:120]}".strip())
        self.slow.append((round(time.monotonic() - began), f"{agent}: {check}"))


# ---- did it really run? --------------------------------------------------

def overdue(now: datetime, runs: dict[str, list[dict]], claims: dict[str, str | None], ready: set[str] = frozenset()) -> list[str]:
    """Agents that should be started now. GitHub can delay or drop a scheduled run without any trace.

    `ready` names agents that have what they need but have never published.
    """
    late = []
    for agent, (_, patience) in AGENTS.items():
        record = runs[agent]
        # One try in six hours, so a broken agent cannot loop.
        if any(r["state"] != "completed" or r["start"] > now - timedelta(hours=6) for r in record):
            continue
        done = [r["end"] for r in record if r["result"] == "success"]
        if (agent in ready) if claims.get(agent) is None else (not done or now - max(done) > patience):
            late.append(agent)
    return late


def check_runs(notes: Notes, now: datetime, runs: dict[str, list[dict]], claims: dict[str, str | None], ready: set[str] = frozenset()) -> list[str]:
    """Returns the agents that should be started again."""
    for agent, (_, patience) in AGENTS.items():
        claim, record = claims.get(agent), runs[agent]
        if claim is None:
            notes.add(agent, "Ran on time", WAITING, "It has what it needs, but has not published yet." if agent in ready else "It has not published anything yet.")
            continue
        good = [r for r in record if r["result"] == "success"]
        age = now - max((r["end"] for r in good), default=datetime.min.replace(tzinfo=timezone.utc))
        on_time = age <= patience
        notes.test(agent, "Ran on time", on_time, f"Last successful run ended {age.total_seconds() / 3600:.0f} hours ago." if good else "GitHub has no successful run.")
        run = inside(when(claim), record)
        notes.test(agent, "The update time is real", run is not None,
                   f"It says it updated at {claim[:16]} UTC. " + ("GitHub shows a run at that time." if run else "GitHub shows no run at that time."))
    return overdue(now, runs, claims, ready)


def check_log(notes: Notes, activity: list[dict], runs: dict[str, list[dict]], now: datetime) -> None:
    recent = [e for e in activity if when(e["at"]) > now - timedelta(days=14) and "by hand" not in e["detail"]]
    owner = lambda e: e.get("agent") or BY_LAYER.get(e["layer"])
    false = [e for e in recent if owner(e) in runs and not inside(when(e["at"]), runs[owner(e)])]
    notes.test("Activity log", "Every entry belongs to a real run", not false,
               f"{len(recent)} entries compared with GitHub's record." if not false else
               f"{len(false)} of {len(recent)} have no run behind them, first: {false[0]['title'][:80]}")


# ---- is Layer 1 right? ---------------------------------------------------

def arxiv_total(start: date, end: date, get=fetch) -> int:
    """arXiv's search service counts for itself. The agent uses a different service."""
    query = urllib.parse.urlencode({"search_query": f"submittedDate:[{start:%Y%m%d}0000 TO {end:%Y%m%d}2359]", "max_results": 1})
    total = ET.fromstring(get(f"https://export.arxiv.org/api/query?{query}")).findtext("{http://a9.com/-/spec/opensearch/1.1/}totalResults")
    if not total or int(total) == 0:
        raise SourceError("arXiv search gave no total")
    return int(total)


def arxiv_dates(ids: list[str], get=fetch) -> dict[str, str]:
    atom = "{http://www.w3.org/2005/Atom}"
    root = ET.fromstring(get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"id_list": ",".join(ids), "max_results": len(ids)})))
    out = {}
    for e in root.findall(f"{atom}entry"):
        found = re.search(r"/abs/(.+?)(?:v\d+)?$", e.findtext(f"{atom}id") or "")
        if found:
            out[found[1]] = (e.findtext(f"{atom}published") or "")[:10]
    if not out:
        raise SourceError("arXiv search returned none of the sampled papers")
    return out


def recount(phrase: str, papers: list[dict]) -> int:
    """A second way to count, written apart from the agent's: search the plain text."""
    *head, last = phrase.split(" ")
    ending = f"(?:{re.escape(last)}s?|{re.escape(last[:-1])}ies)" if last.endswith("y") else f"{re.escape(last)}s?"
    words, joined = [*head, last], ""
    weak = {w for w in words if w in STOP or w.isdigit()}
    number = lambda w: not w.split("-")[0].isalpha()
    for i, text in enumerate([*map(re.escape, head), ending]):
        # Around a word like "on" or a bare number, only the hyphenated form is a name: "on-policy", not "based on policy".
        # "Qwen4-35B" with a hyphen is one name of its own, so "Qwen4 35B" is only the form with a space.
        gap = "-" if i and {words[i - 1], words[i]} & weak else r"\s+" if number(words[i]) else r"[\s\-]+"
        joined += ("" if i == 0 else gap) + text
    pattern = re.compile(r"(?<![a-z0-9])" + (r"(?<![a-z0-9]-)" if number(words[0]) else "") + joined + r"(?![a-z0-9]|-[a-z]*\d)")
    # Abstracts write names in italics: "\\textit{Gaia} DR4", "{\\it Gaia} DR4", "*Gaia* DR4", "Gaia~DR4".
    plain = lambda p: re.sub(r"\\[a-z]+|[{}*~`'/]", " ", f"{p['title']}. {p['text']}".lower())
    return sum(bool(pattern.search(plain(p))) for p in papers)


def check_layer_1(notes: Notes, data: dict, box: dict | None, get=fetch, pick=random.sample) -> None:
    name, papers = "Layer 1", data["papers"]
    end = date.fromisoformat(papers["through"])
    claimed = next(c for c in papers["categories"] if c["code"] == "ALL")["periods"]["week"]["now"]

    def total():
        real = arxiv_total(end - timedelta(days=6), end, get)
        return abs(claimed - real) <= max(20, real * 0.03), f"It counted {claimed:,} papers for the last week. arXiv's search counts {real:,}."
    notes.attempt(name, "The paper count matches arXiv", total)

    if box is None:
        notes.add(name, "The database agrees", UNKNOWN, "The database is not connected.")
        return

    def database():
        day, state = data["run_at"][:10], box["meta"]["state"]["updated"]
        stored = box["weeks"][(end - timedelta(days=6)).isoformat()]["papers"]
        return state >= day and stored == claimed, f"Database updated {state}, site {day}. Papers in the last week: {stored:,} stored, {claimed:,} shown."
    notes.attempt(name, "The database agrees with the site", database)

    latest = [p for k in trends.weeks_back(end - timedelta(days=6), 0, 4) for p in box["recent"].week(k)]

    def history():
        week = date.fromisoformat(pick(papers["weeks"][:-4], 1)[0])
        stored, real = box["weeks"][week.isoformat()]["papers"], arxiv_total(week, week + timedelta(days=6), get)
        return abs(stored - real) <= max(30, real * 0.03), f"Week of {week}, picked at random: {stored:,} papers stored, {real:,} at arXiv."
    notes.attempt(name, "Past weeks match arXiv", history)

    def keywords():
        rows = papers["keywords"]["month"]["rising"]
        if not rows:
            return True, "No keyword was reported."
        sample = pick(rows, min(5, len(rows)))
        counts = [(r["name"], r["now"], recount(r["phrase"], latest)) for r in sample]
        wrong = [c for c in counts if abs(c[1] - c[2]) > max(3, c[2] * 0.1)]
        return not wrong, "Counted again a second way: " + "; ".join(f"{n} {a} shown, {b} found" for n, a, b in (wrong or counts)) + "."
    notes.attempt(name, "Keyword counts are right", keywords)

    def sampled():
        sample = pick(latest, min(8, len(latest)))
        real = arxiv_dates([p["id"] for p in sample], get)
        wrong = [p["id"] for p in sample if p["id"] in real and real[p["id"]] != p["created"]]
        missing = [p["id"] for p in sample if p["id"] not in real]
        return bool(sample) and not wrong and len(missing) <= 1, f"{len(sample)} stored papers looked up on arXiv. Wrong date: {len(wrong)}. Not found: {len(missing)}."
    notes.attempt(name, "Stored papers exist, with the right date", sampled)


def check_fields(notes: Notes, data: dict, fields: list[dict], recent, pick=random.sample) -> None:
    if not data.get("fields"):
        notes.add("Layer 1", "Keyword counts by field are right", WAITING, "No field has been published yet.")
        return
    end = date.fromisoformat(data["papers"]["through"]) - timedelta(days=6)

    def job():
        stale = [f["code"] for f in fields if f["through"] != data["papers"]["through"]]
        lost = {f["code"] for f in data["fields"]} - {f["code"] for f in fields}
        if stale or lost:
            return False, f"Old data: {', '.join(stale) or 'none'}. Missing files: {', '.join(sorted(lost)) or 'none'}."
        latest = [p for k in trends.weeks_back(end, 0, 4) for p in recent.week(k)]
        choices = [(f, r) for f in fields for r in f["keywords"]["month"]["rising"]]
        rows = [(f["code"], r["name"], r["now"], recount(r["phrase"], [p for p in latest if f["code"] in fields_of(p["category"])]))
                for f, r in pick(choices, min(6, len(choices)))]
        wrong = [r for r in rows if abs(r[2] - r[3]) > max(3, r[3] * 0.1)]
        return not wrong, f"{len(fields)} fields. " + "; ".join(f"{c}, {n}: {a} shown, {b} found" for c, n, a, b in (wrong or rows)) + "."
    notes.attempt("Layer 1", "Keyword counts by field are right", job)


# ---- filings and storage -------------------------------------------------

def check_filings(notes: Notes, data: dict | None, get=fetch, read=fetch_start, pick=random.sample) -> None:
    name = "Filings"
    if not data or not data["days"]:
        notes.add(name, "Every filing was read", WAITING, "No filing has been published yet.")
        return

    def complete():
        # SEC keeps a second list, ordered by form. The agent does not use it.
        day = pick(data["days"][:7], 1)[0]
        d = date.fromisoformat(day["date"])
        lines = get(f"{filings.quarter(d)}/form.{d:%Y%m%d}.idx").decode("latin-1").splitlines()
        real = {l.split()[-1] for l in lines if l.strip().endswith(".txt") and re.split(r"\s{2,}", l.strip())[0] in filings.FORMS}
        real = {r.rsplit("/", 1)[-1] for r in real}
        if not real:
            raise SourceError("SEC form list was empty")
        return len(real) == day["filings"] and day["unread"] <= day["filings"] * 0.1, f"{day['date']}: {day['filings']} in our list, {len(real)} at SEC, {day['unread']} could not be read."
    notes.attempt(name, "Every filing was read", complete)

    def quotes():
        rows = data["highlights"]
        if not rows:
            return True, "No filing is highlighted."
        wrong, sample = [], pick(rows, min(4, len(rows)))
        for h in sample:
            folder = f"{h['url'].rsplit('/', 1)[0]}/{h['id']}.txt"
            text = " ".join(d["text"] for d in filings.documents(read(folder, filings.READ_LIMIT).decode("utf-8", "replace")))
            if not quote_exists(h["quote"], Candidate("", "", [{"kind": "filing", "text": text}])):
                wrong.append(h["company"])
        return not wrong, f"{len(sample)} highlights opened again at SEC." if not wrong else f"Quote not in the filing: {', '.join(wrong)}."
    notes.attempt(name, "Highlights are in the filings", quotes)


def check_funding(notes: Notes, data: dict | None, weeks, get=fetch, read=fetch_start, pick=random.sample) -> None:
    name = "Funding"
    if not data or not data.get("industries"):
        notes.add(name, "Raises match SEC", WAITING, "No raises have been published yet.")
        return
    if weeks is None:
        notes.add(name, "Every raise was read", UNKNOWN, "The database is not connected.")
    else:
        def complete():
            end = date.fromisoformat(data["through"])
            days = filings.listed_days(end - timedelta(days=20), end, get)
            d = pick(days, 1)[0]
            lines = get(f"{filings.quarter(d)}/form.{d:%Y%m%d}.idx").decode("latin-1").splitlines()
            real = {l.split()[-1] for l in lines if re.match(r"D\s{2,}", l) and l.strip().endswith(".txt")}
            real = {r.rsplit("/", 1)[-1] for r in real}
            ours = sum(r["date"] == d.isoformat() for r in weeks[trends.monday(d).isoformat()])
            return bool(real) and abs(len(real) - ours) <= max(2, len(real) * 0.03), f"{d}: {ours} stored, {len(real)} at SEC."
        notes.attempt(name, "Every raise was read", complete)

    def amounts():
        rows = data["highlights"]
        if not rows:
            return True, "No raise is highlighted."
        sample, wrong = pick(rows, min(5, len(rows))), []
        for h in sample:
            text = read(f"{h['url'].rsplit('/', 1)[0]}/{h['id']}.txt", 2_000_000).decode("utf-8", "replace")
            real = ET.fromstring(text[text.index("<edgarSubmission"):text.index("</edgarSubmission>") + 18])
            sold = float(real.findtext(".//totalAmountSold") or 0)
            if sold != h["sold"] or (real.findtext(".//primaryIssuer/entityName") or "").strip() != h["name"]:
                wrong.append(f"{h['name']} {h['sold']:,} shown, {sold:,.0f} at SEC")
        return not wrong, f"{len(sample)} forms opened again at SEC." if not wrong else "; ".join(wrong) + "."
    notes.attempt(name, "Amounts match the forms", amounts)


def check_hiring(notes: Notes, data: dict | None, get=fetch, pick=random.sample) -> None:
    name = "Hiring"
    if not data or not data.get("postings"):
        notes.add(name, "Job postings match a second source", WAITING, "No hiring data has been published yet.")
        return
    rows = {r["name"]: r for r in data["postings"]["rows"]}

    def fred(series: str, day: str) -> float:
        # The Federal Reserve Bank of St. Louis keeps its own copy. The agent does not use it.
        lines = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={day}&coed={day}").decode().splitlines()
        return float(next(l.split(",")[1] for l in lines if l.startswith(day)))

    def copies():
        day, out, good = data["postings"]["through"], [], True
        for series, sector in (("IHLIDXUS", "All postings"), ("IHLIDXUSTPSOFTDEVE", "Software Development")):
            real, shown = fred(series, day), rows[sector]["latest"]
            good &= abs(real - shown) <= 1.5  # Indeed revises a little from week to week
            out.append(f"{sector} {shown} shown, {real:.1f} at the St. Louis Fed")
        return good, f"{day}: {'; '.join(out)}."
    notes.attempt(name, "Job postings match a second source", copies)

    def again():
        end = date.fromisoformat(data["postings"]["through"])
        lines = [l for l in get("https://raw.githubusercontent.com/hiring-lab/job_postings_tracker/master/US/job_postings_by_sector_US.csv").decode().splitlines() if ",total postings," in l]
        if max(l[:10] for l in lines) != end.isoformat():
            return True, "Indeed has published newer data since the last run, so there is nothing to compare."
        wrong, sample = [], pick([r for r in rows if r != "All postings"], 4)
        for s in sample:
            days = {l[:10]: float(l.split(",")[2]) for l in lines if l.split(",total postings,")[1].strip('"') == s}
            part = lambda first: sum(days[(end - timedelta(days=7 * i)).isoformat()] for i in range(first, first + 4))
            change, shown = (part(0) / part(4) - 1) * 100, rows[s]["periods"]["month"]["change"]
            if abs(change - shown) > 0.06:
                wrong.append(f"{s}: {shown} shown, {change:.1f} found")
        return not wrong, "; ".join(wrong) + "." if wrong else f"Counted again from Indeed's file: {', '.join(sample)}."
    notes.attempt(name, "Changes are right", again)

    if data.get("openings"):
        def official():
            total, parts = data["openings"]["rows"][0]["openings"], sum(r["openings"] for r in data["openings"]["rows"][1:])
            real = fred("JTSJOL", data["openings"]["month"] + "-01") * 1000
            return real == total and abs(parts - total) <= total * 0.01, f"{data['openings']['month']}: {total:,} shown, {real:,.0f} at the St. Louis Fed. The industries add up to {parts:,}."
        notes.attempt(name, "Job openings match the official total", official)


def check_patents(notes: Notes, data: dict | None, box: dict | None, on_day=uspto.on_day, pick=random.sample) -> None:
    name = "Patents"
    if not data or not data.get("keywords"):
        notes.add(name, "Application counts match USPTO", WAITING, "No patents have been published yet.")
        return
    end = trends.monday(date.fromisoformat(data["through"]))
    shown = next(c for c in data["categories"] if c["code"] == "ALL")["periods"]["week"]["now"]

    def last():
        # USPTO's search is another service than the weekly files the agent reads.
        real = on_day(data["through"])
        return abs(shown - real) <= max(20, real * 0.02), f"{data['through']}: {shown:,} counted, {real:,} in USPTO's search."
    notes.attempt(name, "Application counts match USPTO", last)
    if box is None:
        notes.add(name, "Past weeks match USPTO", UNKNOWN, "The database is not connected.")
        return

    def past():
        week = date.fromisoformat(pick(data["weeks"][:-4], 1)[0])
        day = (week + timedelta(days=3)).isoformat()
        stored, real = box["weeks"][week.isoformat()]["papers"], on_day(day)
        return abs(stored - real) <= max(30, real * 0.03), f"{day}, picked at random: {stored:,} stored, {real:,} in USPTO's search."
    notes.attempt(name, "Past weeks match USPTO", past)

    def words():
        rows = data["keywords"]["month"]["rising"]
        if not rows:
            return True, "No keyword was reported."
        latest = [p for k in trends.weeks_back(end, 0, 4) for p in box["recent"].week(k)]
        counts = [(r["name"], r["now"], recount(r["phrase"], latest)) for r in pick(rows, min(5, len(rows)))]
        wrong = [c for c in counts if abs(c[1] - c[2]) > max(3, c[2] * 0.1)]
        return not wrong, "Counted again a second way: " + "; ".join(f"{n} {a} shown, {b} found" for n, a, b in (wrong or counts)) + "."
    notes.attempt(name, "Keyword counts are right", words)


def check_companies(notes: Notes, data: dict | None, layers: list[dict | None], get=fetch, pick=random.sample) -> None:
    name = "Companies"
    if not data:
        notes.add(name, "Every signal has its source", WAITING, "The company search has not published yet.")
        return
    rows, raw = data["companies"], json.dumps([x for x in layers if x], ensure_ascii=False)
    now = [(c, s) for c in rows for s in c["signals"] if s.get("now")]
    # Every address must stand in the data of the layer. Sources may have changed since the last run, so a few may be gone.
    lost = [c["name"] for c, s in now if s["url"] and json.dumps(s["url"], ensure_ascii=False)[1:-1] not in raw and s["layer"] != 2]
    notes.test(name, "Every signal has its source", len(lost) <= len(now) * 0.1, f"{len(now)} signals compared with the data of the layers." + (f" Not there now: {', '.join(sorted(set(lost))[:5])}." if lost else ""))
    wrong = [c["name"] for c in rows if c["layers"] != sorted({s["layer"] for s in c["signals"]}) and len(c["signals"]) < 12]
    chosen = companies.review()
    hidden = [c["name"] for c in rows if companies.plain(c["name"]) in {companies.plain(n) for n in chosen["hidden"]}]
    notes.test(name, "Layers and choices are right", not wrong and not hidden, f"{len(rows)} companies counted again, {len(chosen['hidden'])} hidden by the owner." + (f" Wrong: {', '.join((wrong + hidden)[:5])}." if wrong or hidden else ""))

    def ticker():
        found = [c for c in rows if c["cik"] and c["ticker"]]
        if not found:
            return True, "No listed company is shown."
        c = pick(found, 1)[0]
        # The agent reads one list of all companies. This opens the SEC's own record of one.
        record = json.loads(get(f"https://data.sec.gov/submissions/CIK{int(c['cik']):010d}.json"))
        return c["ticker"] in record["tickers"], f"{c['name']}: {c['ticker']} shown, {', '.join(record['tickers']) or 'none'} in the SEC's record of {record['name']}."
    notes.attempt(name, "Tickers are right", ticker)

    def foreign():
        found = [c for c in rows if "wikidata.org/wiki/" in c.get("listing", "")]
        if not found:
            return True, "No company listed only outside the US is shown."
        c = pick(found, 1)[0]
        number = c["listing"].rsplit("/", 1)[1]
        page = json.loads(get(f"https://www.wikidata.org/wiki/Special:EntityData/{number}.json"))["entities"][number]
        codes = {t["datavalue"]["value"] for x in page["claims"].get("P414", []) for t in x.get("qualifiers", {}).get("P249", []) if "datavalue" in t}
        return c["ticker"].rsplit(".", 1)[0] in codes, f"{c['name']}: {c['ticker']} shown, {', '.join(sorted(codes)) or 'none'} in the record of {page['labels']['en']['value']}."
    notes.attempt(name, "Listings outside the US are right", foreign)


def check_startups(notes: Notes, data: dict | None, pages: dict[str, dict], kept, get=fetch_start, pick=random.sample) -> None:
    name = "Startups"
    if not data:
        notes.add(name, "Raises match the SEC", WAITING, "The list of startups has not published yet.")
        return
    rows = data["companies"]

    def raises():
        r = pick([r for r in rows if r.get("raises")], 1)[0]
        day, sold, number = r["raises"][0]
        text = get(f"{filings.BASE}/edgar/data/{r['cik']}/{number.replace('-', '')}/primary_doc.xml", 2_000_000).decode("utf-8", "replace")
        real = int(float((re.search(r"<totalAmountSold>\s*([\d.]+)", text) or [None, "0"])[1]))
        firm = html.unescape((re.search(r"<entityName>\s*([^<]*?)\s*</entityName>", text) or [None, ""])[1])
        return real == sold and companies.plain(r["name"]).split()[0] in companies.plain(firm), f"{r['name']}, picked at random: ${sold:,} shown for {day}, ${real:,} in the SEC form of {firm}."
    notes.attempt(name, "Raises match the SEC", raises)
    chosen = startups.choices()
    on = {companies.plain(p["name"]) for p in pages.values() if p["followed"]} | {companies.plain(x["name"]) for x in data["followed"]}
    wrong = [n for n in chosen["stop"] if companies.plain(n.split("|")[0]) in on]
    lost = [x["name"] for x in data["followed"] if x["by"] == "agent" and not x["page"]]
    notes.test(name, "The follow list is right", not wrong and not lost and len(data["followed"]) <= data["slots"] + len(chosen["follow"]), f"{len(data['followed'])} followed, {len(chosen['follow'])} chosen and {len(chosen['stop'])} stopped by the owner."
               + (f" Wrong: {', '.join((wrong + lost)[:5])}." if wrong or lost else ""))
    late = [p["name"] for p in pages.values() if p["followed"] and datetime.now(timezone.utc).date() - date.fromisoformat(p["looked"]) > timedelta(days=2 * profile.LOOK_DAYS)]
    notes.test(name, "Every followed company was looked at", len(late) <= len(data["followed"]) * 0.2 or bool(data["did"]["stopped"]), f"{len(late)} of {len(data['followed'])} wait for more than two weeks." + (f" {data['did']['stopped']}." if data["did"]["stopped"] else ""))
    if not pages:
        return
    if kept is None:
        notes.add(name, "The proof stands on the pages", UNKNOWN, "The database is not connected.")
        return

    def proof():
        quotes = [(kept[i]["name"], q) for i in pick(sorted(pages), min(4, len(pages))) if i in kept for q in pick(kept[i]["quotes"], min(1, len(kept[i]["quotes"])))]
        read = profile.Pages(get)
        seen = [(n, q, read.text(q["url"])) for n, q in quotes]
        opened = [(n, q, t) for n, q, t in seen if t is not None]
        if not opened:
            return True, "None of the pages picked at random could be opened today."
        bad = [n for n, q, t in opened if not profile.stands(q["quote"], t)]
        # A page can change after it was read, so one that no longer holds its words is not yet a failure.
        return len(bad) <= 1, f"{len(opened)} claims picked at random and their pages opened again. Words not there now: {', '.join(bad) or 'none'}."
    notes.attempt(name, "The proof stands on the pages", proof)


def check_memos(notes: Notes, memos: list[dict] | None, calls: list[dict] | None, public: set[str]) -> None:
    """Memos are private, so nothing here may name a company."""
    if memos is None or calls is None:
        notes.add("Memos", "Both partners were really asked", UNKNOWN, "The database is not connected.")
        return
    if not memos:
        return
    since = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat(timespec="seconds")
    recent = [m for m in memos if m["at"] >= since]
    asked = {(t, p): sum(c.get("task") == task_name(load_prompt(t)) and c["model"] == p and not c.get("purpose") for c in calls) for t in ("memo_view", "memo_reply") for p in (OPUS, NEON)}
    notes.test("Memos", "Both partners were really asked", min(asked.values()) >= len(recent), f"{len(recent)} memos in 60 days. Receipts of views and answers: Claude Opus {asked['memo_view', OPUS]} and {asked['memo_reply', OPUS]}, Gemini Neon {asked['memo_view', NEON]} and {asked['memo_reply', NEON]}.")
    shown, open_ = {m["_id"] for m in memos if m.get("public")}, public
    notes.test("Memos", "Private memos stay private", open_ <= shown, f"{len(memos)} memos, {len(shown)} made public by the owner or brought by the analysts, {len(open_)} on the open site.")


def check_picks(notes: Notes, reports: list[dict], kept: set[str] | None, calls: list[dict] | None, young: dict | None) -> None:
    """The two analysts judge for themselves. What can be checked is that both were asked, that numbers stand in the facts, and that a judgment says it is one."""
    name = "AI's Picks"
    if not reports:
        notes.add(name, "Both analysts were really asked", WAITING, "No report has been written yet.")
        return
    last = reports[0]
    if calls is None or kept is None:
        notes.add(name, "Both analysts were really asked", UNKNOWN, "The database is not connected.")
    else:
        since = (when(last["written_at"]) - timedelta(minutes=5)).isoformat(timespec="seconds")
        until = (when(last["written_at"]) + timedelta(hours=2)).isoformat(timespec="seconds")
        asked = {(t, m): sum(c.get("task") == task_name(load_prompt(t)) and c["model"] == m and since <= c["at"] <= until for c in calls) for t in ("picks_sectors", "picks_choose") for m in (OPUS, NEON)}
        notes.test(name, "Both analysts were really asked", min(asked.values()) >= 1, f"Receipts for {last['id']}: Claude Opus {asked['picks_sectors', OPUS]} and {asked['picks_choose', OPUS]}, Gemini Neon {asked['picks_sectors', NEON]} and {asked['picks_choose', NEON]}.")
        lost = kept - {r["id"] for r in reports}
        notes.test(name, "Every report is kept", not lost, f"{len(reports)} on the site, {len(kept)} in the database.")
    bad = []
    for a in last["analysts"]:
        text = {f["n"]: f["text"] for f in a["facts"]}
        for s in a["sectors"]:
            for r in s["why"] + s["against"]:
                if not report._numbers(r["text"]) <= report._numbers(" ".join(text.get(n, "") for n in r["facts"])) or (r["kind"] == "judgment") != (not r["facts"]):
                    bad.append(r["text"][:80])
    notes.test(name, "Numbers stand in the facts", not bad, "Every number of a reason stands in the facts that it names, and a judgment holds none." if not bad else f"{len(bad)} reasons do not fit, first: {bad[0]}")
    if young and young["run_at"] > last["written_at"]:
        stop = {companies.plain(n.split("|")[0].replace("-", " ")) for n in startups.choices()["stop"]}
        on = {x["id"] for x in young["followed"]}
        left = [p["name"] for r in reports for p in r["picks"] if p["company"] not in on and companies.plain(p["name"]) not in stop and companies.plain(p["company"].replace("-", " ")) not in stop]
        notes.test(name, "Every pick is followed", not left, "All picks are followed, so one can see later who was right." if not left else f"Not followed: {', '.join(left[:5])}.")


def check_reports_saved(notes: Notes, site: set[str], database: set[str] | None) -> None:
    """No report may disappear. The first one was written before reports were also kept in the database."""
    if database is None:
        notes.add("Weekly report", "Every report is kept", UNKNOWN, "The database could not be asked.")
        return
    lost = database - site
    notes.test("Weekly report", "Every report is kept", not lost, f"{len(site)} on the site, {len(database)} also in the database."
               + (" The first report is older than the copies in the database, so it stands only on the site, and a new run cannot add it." if len(site) == len(database) + 1 else "") + (f" Missing on the site: {', '.join(sorted(lost))}." if lost else ""))


def check_shortage(notes: Notes, data: dict | None, get=fetch, pick=random.sample, bls=None) -> None:
    name = "Layer 4"
    if not data:
        notes.add(name, "Every source was read", WAITING, "Nothing has been published yet.")
        return
    bad = [f"{k}: {s['message'][:80]}" for k, s in data["sources"].items() if s["status"] != "ok"]
    notes.test(name, "Every source was read", not bad, f"{len(data['sources']) - len(bad)} of {len(data['sources'])} sources were read." + (f" {'; '.join(bad)}" if bad else ""))
    rows = data["bottlenecks"]

    def price():
        found = [n for b in rows for n in b["numbers"] if n["kind"] == "price"]
        if not found:
            return True, "No price is shown."
        n = pick(found, 1)[0]
        # The agent reads a file of all prices. This asks the government's other service for one.
        answer = (bls or hiring.post)(hiring.BLS, {"seriesid": [n["series"]]})
        values = {f"{r['year']}-{r['period'][1:]}": float(r["value"]) for r in answer["Results"]["series"][0]["data"] if r["period"] != "M13" and r["value"] != "-"}
        last = data["numbers"]["prices"]["month"]
        real = (values[last] / values[f"{int(last[:4]) - 1}{last[4:]}"] - 1) * 100
        return abs(real - n["year"]) <= 0.2, f"{n['name']}: {n['year']}% in a year shown, {real:.1f}% at the government's other service."
    notes.attempt(name, "Prices are right", price)

    def waiting():
        found = [n for b in rows for n in b["numbers"] if n["kind"] == "orders"]
        if not found:
            return True, "No unfilled orders are shown."
        n = pick(found, 1)[0]
        # Read again in another way: line by line, only this industry and only the last month.
        z = zipfile.ZipFile(io.BytesIO(get(shortage.M3)))
        lines = z.read(next(x for x in z.namelist() if x.endswith(".csv"))).decode("latin-1").splitlines()
        number = next(l.split(",")[0] for l in lines if re.match(r"\d+," + re.escape(n["series"]) + ",", l))
        month = datetime.strptime(data["numbers"]["orders"]["month"], "%Y-%m").strftime("%b-%Y")
        period = next(l.split(",")[0] for l in lines if re.fullmatch(r"\d+," + month, l.strip()))
        kinds = {l.split(",")[1]: l.split(",")[0] for l in lines if re.match(r"\d+,(UO|VS),", l)}
        value = lambda k: float(next(l.rsplit(",", 1)[1] for l in lines if l.startswith(f"{period},{number},{kinds[k]},1,1,")))
        real = value("UO") / value("VS")
        return abs(real - n["months"]) <= 0.02, f"{n['name']}: {n['months']} months of orders shown, {real:.2f} counted again from the Census file."
    notes.attempt(name, "Unfilled orders are right", waiting)

    def said():
        found = [(b, c) for b in rows for c in b["companies"]]
        if not found:
            return True, "No company is quoted."
        lost = []
        chosen = pick(found, min(3, len(found)))
        for b, c in chosen:
            text = " ".join(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", get(c["url"]).decode("utf-8", "replace"))).split())
            plain = lambda t: re.sub(r"[^a-z0-9]+", "", html.unescape(t).lower())
            if plain(c["quote"]) not in plain(text):
                lost.append(c["company"])
        return not lost, f"{len(chosen)} filings were opened again and searched for the quoted words." + (f" Not found: {', '.join(lost)}." if lost else "")
    notes.attempt(name, "Companies really said it", said)

    broken = [b["name"] for b in rows if ("numbers" in b["places"]) != bool(b["numbers"]) or ("companies" in b["places"]) != (b["said_by"] >= shortage.AGREE)
              or ("news" in b["places"]) != (len({shortage.site(n["url"]) for n in b["news"]}) >= shortage.AGREE) or not b["places"]]
    notes.test(name, "Every row has its evidence", not broken, f"{len(rows)} rows counted again." if not broken else f"Wrong: {', '.join(broken[:5])}.")


def check_spread(notes: Notes, data: dict | None, get=fetch, sleep=time.sleep, pick=random.sample) -> None:
    name = "Layer 2"
    if not data:
        notes.add(name, "Every community was read", WAITING, "No community data has been published yet.")
        return
    names = {c["id"]: c["name"] for c in data["communities"]}
    bad = [names[k] for k, s in data["sources"].items() if s["status"] != "ok"]
    silent = [e["name"] for e in data["experts"] if e["status"] != "ok"]
    notes.test(name, "Every community was read", not bad and len(silent) <= len(data["experts"]) * 0.2,
               f"{len(names) - len(bad)} of {len(names)} communities and {len(data['experts']) - len(silent)} of {len(data['experts'])} experts were read." + (f" Not read: {', '.join(bad + silent)}." if bad or silent else ""))
    if not data.get("topics"):
        notes.add(name, "People are counted right", WAITING, "The past year is still being read.")
        return
    weeks = [date.fromisoformat(w) for w in data["weeks"][-4:]]
    start = lambda d: int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())

    def people():
        rows = data["rising"].get("hacker-news") or []
        if not rows:
            return True, "No keyword was reported for Hacker News."
        out = []
        for r in pick(rows, min(3, len(rows))):
            # The agent reads everything and counts. This asks the search for the words only, and counts another way.
            # Only the longest word is searched. The search also finds words that begin with it, such as "agents".
            word = max(r["phrase"].split(), key=len)
            hits, real = communities.hn_search([(start(w), start(w + timedelta(days=7))) for w in weeks], get, sleep, word), 0
            for w in weeks:
                by: dict[str, list[dict]] = {}
                for h in hits:
                    if start(w) <= h["at"] < start(w + timedelta(days=7)):
                        by.setdefault(h["who"], []).append(h)
                found = sum(recount(r["phrase"], posts) > 0 for posts in by.values())
                real += found if found >= 3 else 0  # weeks with fewer people are not stored
            out.append((r["name"], r["now"], real))
        wrong = [o for o in out if abs(o[1] - o[2]) > max(4, o[2] * 0.2)]
        return not wrong, "Different people in each of four weeks, counted a second way: " + "; ".join(f"{n} {a} shown, {b} found" for n, a, b in (wrong or out)) + "."
    notes.attempt(name, "People are counted right", people)

    def views():
        rows = [t for t in data["topics"] if t["wikipedia"] and t["views"]]
        if not rows:
            return True, "No topic has a Wikipedia page."
        t = pick(rows, 1)[0]
        # Wikipedia itself answers here. The agent uses the separate statistics service.
        d = json.loads(get("https://en.wikipedia.org/w/api.php?action=query&format=json&prop=pageviews&pvipdays=60&titles=" + urllib.parse.quote(t["wikipedia"])))
        days = next(iter(d["query"]["pages"].values()))["pageviews"]
        real = sum(v or 0 for k, v in days.items() if weeks[0].isoformat() <= k <= (weeks[-1] + timedelta(days=6)).isoformat())
        shown = sum(t["views"][-4:])
        return abs(real - shown) <= max(30, real * 0.05), f"{t['wikipedia']}: {shown:,} readers in four weeks shown, {real:,} at Wikipedia."
    notes.attempt(name, "Wikipedia readers are right", views)

    broken = [t["name"] for t in data["topics"] if t["score"] != sum(t["parts"].values()) or not 0 <= t["score"] <= 100
              or t["signal"] and not all(v is True for v in t["gates"].values())
              or t["jackpot"] and not (t["stage"] == "early" and len(t["joined"]) >= 2 and t["expert_count"] and t["parts"]["public"])]
    notes.test(name, "Scores follow the rules", not broken, f"{len(data['topics'])} scores added up again, and every label compared with its conditions." if not broken else f"Wrong: {', '.join(broken[:5])}.")

    def said():
        rows = [(t, m) for t in data["topics"] for m in t["experts"]]
        if not rows:
            return True, "No expert is quoted."
        feeds = {e["name"]: e["feed"] for e in communities.sources()["experts"]}
        t, m = pick(rows, 1)[0]
        post = next((p for p in communities.feed(get(feeds[m["expert"]])) if p["url"] == m["url"]), None)
        if post is None:
            return True, f"{m['expert']}'s post is too old to be in the feed now, so there is nothing to compare."
        return recount(t["phrase"], [post]) > 0, f"{m['expert']}'s post was opened again and searched for “{t['name']}”."
    notes.attempt(name, "Experts really wrote about it", said)


SPACE_MB = 512  # MongoDB's free cluster


def check_space(notes: Notes, stats: dict, parts: dict[str, dict] | None = None) -> dict:
    """A free cluster counts documents and indexes, not the space on disk. Above 70% it is time to clean up or pay."""
    used = (stats["dataSize"] + stats["indexSize"]) / 1e6
    share = used / SPACE_MB
    notes.test("Database", "There is room left", share < 0.7, f"{used:.0f} MB of {SPACE_MB} MB used ({share:.0%}).")
    return {"used_mb": round(used, 1), "limit_mb": SPACE_MB, "share": round(share, 3),
            "parts_mb": {k: round((v["size"] + v.get("totalIndexSize", 0)) / 1e6, 1) for k, v in sorted((parts or {}).items(), key=lambda i: -i[1]["size"])}}


# ---- did the models really judge, and honestly? --------------------------

def reasons_key(judged: dict) -> str:
    """Changes when a published reason, its evidence or the rules for reading them change."""
    text = load_prompt("supervisor") + json.dumps([[k, (r["final"] or {}).get("reason"), [e["text"] for e in r["evidence"]]] for k, r in judged.items()])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def check_verdicts(notes: Notes, data: dict, calls: list[dict] | None, auditor=None) -> None:
    name, checked = "Cross-check", data.get("checked") or {}
    judged = {k: r for k, r in checked.items() if r["tag"] != NO_RESULT}
    if not checked:
        notes.add(name, "Two models judged", WAITING, "Nothing has been judged yet.")
        return
    if not judged:
        notes.test(name, "Two models judged", False, "No keyword got a verdict.")
        return
    bad_tag, bad_quote = [], []
    for r in judged.values():
        said = {k: Verdict(**v) for k, v in r["opinions"].items()}
        first = {k: Verdict(**v) for k, v in (r.get("blind") or {}).items()}
        a, b = said.get("primary"), said.get("second")
        if r["tag"] in (AGREED, AGREED_AFTER_DEBATE):
            same = bool(a and b) and same_answer(a, b)
            blind = len(first) == 2 and same_answer(*first.values()) and all(v.quote_verified or not v.is_signal for v in first.values())
            if not same or blind != (r["tag"] == AGREED):
                bad_tag.append(r["name"])
        elif r["tag"] == DISPUTED and a and b and same_answer(a, b) and not r["note"]:
            bad_tag.append(r["name"])
        elif r["tag"] == NO_REASON and r["final"] is not None:
            bad_tag.append(r["name"])
        candidate = Candidate("", r["name"], r["evidence"])
        if any(v.quote_verified and not quote_exists(v.quote, candidate) for v in said.values()):
            bad_quote.append(r["name"])
    notes.test(name, "Agreement tags are honest", not bad_tag, f"{len(judged)} verdicts compared with what each model said." if not bad_tag else f"Wrong tag: {', '.join(bad_tag)}.")
    notes.test(name, "Quotes are in the sources", not bad_quote, f"{len(judged)} verdicts searched again." if not bad_quote else f"Quote not found: {', '.join(bad_quote)}.")

    if calls is None:
        notes.add(name, "Both models were really called", UNKNOWN, "The database is not connected.")
    else:
        # Verdicts on unchanged evidence are reused, so the receipts can be older than the last run.
        task = task_name(load_prompt("analyst"))
        kept = [c for c in calls if c.get("receipt") and c.get("task") == task and not c.get("purpose")]  # a test by the owner is not a verdict
        made = {p: sum(c["provider"] == p for c in kept) for p in ("gemini", "claude")}
        notes.test(name, "Both models were really called", all(made.values()),
                   f"Receipts from the model companies in the last 45 days: Gemini {made['gemini']}, Claude {made['claude']}.")

    if auditor is not None:
        def audit():
            rows = [{"n": i, "text": r["final"]["reason"], "evidence": [e["text"] for e in r["evidence"]]}
                    for i, r in enumerate(judged.values()) if r["final"] and r["final"]["reason"]]
            if not rows:
                return True, "No keyword had a final verdict."
            text = json.dumps(rows, ensure_ascii=False)
            reply = auditor.ask(load_prompt("supervisor"), f"<reasons>\n{text}\n</reasons>", 2048).text
            listed = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip()))["unsupported"]
            names = [r["name"] for r in judged.values()]
            wrong = [names[u["n"]] for u in listed if isinstance(u.get("n"), int) and 0 <= u["n"] < len(names)]
            return not wrong, f"A larger model read {len(rows)} reasons next to their evidence." if not wrong else f"Reason goes beyond the evidence: {', '.join(wrong)}."
        try:
            notes.attempt(name, "Reasons fit the evidence", audit)
        except Exception as e:  # budget or model trouble is not the agent's fault
            notes.add(name, "Reasons fit the evidence", UNKNOWN, f"Could not check: {type(e).__name__}")


def check_spending(notes: Notes, usage: dict, ledger, month: str) -> None:
    for provider in ("claude", "gemini"):
        real, shown = ledger.spent(f"{provider}:{month}"), usage[provider]["spent"] if usage["month"] == month else 0
        notes.test("Budget", f"{provider.title()} spending is true and under the cap", real <= usage[provider]["cap"] and shown <= real + 0.001,
                   f"${real:.2f} recorded, ${shown:.2f} shown at the last run, cap ${usage[provider]['cap']:.0f}.")


def check_choices(notes: Notes, raw: str, calls: list[dict] | None) -> None:
    """The owner chooses models in the Admin page. The receipts show which model was really asked."""
    try:
        chosen, wrong = json.loads(raw), []
        for task, given in chosen.items():
            wrong += [f"{task}: {c.get('model')}" for p, c in given.items() if c.get("model") not in TASKS.get(task, {}).get(p, [])]
    except (ValueError, AttributeError):
        notes.test("Budget", "The chosen models are used", False, "The file with the choices cannot be read.")
        return
    if not chosen:
        return
    if calls is None:
        notes.add("Budget", "The chosen models are used", UNKNOWN, "The database is not connected.")
        return
    seen = 0
    for task, given in chosen.items():
        first = task_name(load_prompt(task)) if task in TASKS else None
        for provider, c in given.items():
            after = [x for x in calls if x.get("task") == first and x["provider"] == provider and not x.get("purpose") and x["at"] > (when(c["since"]) + timedelta(minutes=45)).isoformat(timespec="seconds")]
            seen += len(after)
            wrong += sorted({f"{task}: {x['model']} was asked" for x in after if x["model"] != c["model"]})
    notes.test("Budget", "The chosen models are used", not wrong, f"{sum(len(g) for g in chosen.values())} choices of the owner compared with {seen} receipts." + (f" Wrong: {', '.join(wrong[:4])}." if wrong else ""))


# ---- Layer 3 and the report ----------------------------------------------

def check_layer_3(notes: Notes, data: dict, get=layer_3.fetch, pick=random.sample) -> None:
    def census():
        rows = {(r["naics_sector"], r["year"]): r for r in csv.DictReader(io.StringIO(get(layer_3.BFS_URL).decode("utf-8-sig")))
                if (r["sa"], r["geo"], r["series"]) == ("U", "US", "BA_BA")}
        y, m = map(int, data["census"]["latest_month"].split("-"))
        months = [(y - (m - i <= 0), (m - i - 1) % 12) for i in range(3)]
        sample = pick(data["census"]["sectors"], 4)
        wrong = []
        for s in sample:
            real = sum(int(rows[s["code"], str(yy)][layer_3.MONTHS[mm]]) for yy, mm in months)
            if abs(real - s["applications_3m"]) > real * 0.01:
                wrong.append(f"{s['name']} {s['applications_3m']:,} shown, {real:,} at Census")
        return not wrong, f"{len(sample)} sectors added up again from the Census file." if not wrong else "; ".join(wrong) + "."
    if data.get("census"):
        notes.attempt("Layer 3", "Numbers match the Census file", census)

    def connecticut():
        ct = data["connecticut"]
        top = max(ct["rising"], key=lambda r: r["now"] - r["before"])
        rows = {}
        for label, back in (("now", 0), ("before", 1)):
            a, b = (date.fromisoformat(ct[k]) for k in ("from", "to"))
            a, b = a.replace(year=a.year - back), b.replace(year=b.year - back)
            query = urllib.parse.urlencode({"$limit": "5000", "$where": f'naics_code like "%{top["code"]}%" AND date_registration>="{a}" AND date_registration<"{b}" '
                                            'AND status!="Rejected" AND citizenship="Domestic"'})
            rows[label] = json.loads(get(f"{layer_3.CT_URL}?{query}"))
        same = all(abs(len(rows[k]) - top[k]) <= max(3, top[k] * 0.03) for k in rows)
        # Many companies at one address, or on one day, is one person's bulk filing and not a trend.
        def largest(field) -> tuple[str, int]:
            seen = Counter(str(r[field]).strip().lower()[:60] for r in rows["now"] if r.get(field))
            return seen.most_common(1)[0] if seen else ("", 0)
        fields = {f for r in rows["now"] for f in r}
        street = max((largest(f)[1] for f in fields if "street" in f), default=0)
        day = largest("date_registration")[1]
        share = max(street, day) / max(1, len(rows["now"]))
        return same and share < 0.2, (f"{top['name']}: {len(rows['before'])} to {len(rows['now'])} when listed one by one, {top['before']} to {top['now']} shown. "
                                      f"Most at one street address: {street}. Most on one day: {day}.")
    if (data.get("connecticut") or {}).get("rising"):
        notes.attempt("Layer 3", "The largest Connecticut rise is real companies", connecticut)


def check_report(notes: Notes, latest: dict | None, facts: dict | None, pdf: Path | None, saved: dict | None = None, runs: list[str] = (), figures: list[dict] | None = None) -> None:
    """`facts` is made from the data of this moment, `saved` is what the report was written from, `runs` is when each source last ran."""
    if latest is None:
        notes.add("Weekly report", "Numbers come from the data", WAITING, "No report has been written yet.")
        return
    ok = pdf is not None and pdf.exists() and pdf.read_bytes()[:4] == b"%PDF" and pdf.stat().st_size > 5000
    notes.test("Weekly report", "The PDF is a real file", ok, f"{pdf.stat().st_size // 1024} KB." if ok else "The PDF is missing or broken.")
    if latest.get("ko") and pdf is not None:
        other = pdf.with_name(f"{pdf.stem}-ko.pdf")
        notes.test("Weekly report", "The Korean PDF is a real file", other.exists() and other.read_bytes()[:4] == b"%PDF" and other.stat().st_size > 5000, f"{len(latest['ko'])} texts are in Korean." if other.exists() else "It is missing.")
    if saved:
        charts = saved.get("figures", [])
        saved = {k: v for k, v in saved.items() if k != "figures"}
        allowed = report._numbers(json.dumps(saved, ensure_ascii=False))
        extra = {n for s in [latest["headline"], *report._all(latest)] for n in report._numbers(s)} - allowed
        notes.test("Weekly report", "Numbers come from the data", not extra, "Every number was found in the data it was written from." if not extra else f"Not in the data: {', '.join(sorted(extra)[:6])}.")
        # Sources change every day, so this is only possible until the next one runs.
        written = datetime.fromisoformat(latest["written_at"])
        if facts and all(datetime.fromisoformat(r) < written - timedelta(minutes=90) for r in runs):
            same = facts == {k: v for k, v in saved.items() if k != "changes"} and (figures is None or figures == charts == latest.get("figures", []))
            notes.test("Weekly report", "It was written from the published data", same, f"The saved data, {len(charts)} charts and the site's data are the same." if same else "The saved data differs from the site's data.")
    else:
        notes.add("Weekly report", "Numbers come from the data", UNKNOWN, "The data it was written from was not saved.")


TRUST, CAREFUL, DO_NOT = "trust", "careful", "do_not_trust"


def claims_for(first: dict | None, third: dict | None, latest: dict | None, activity: list[dict], previous: dict | None, filed: dict | None = None, raised: dict | None = None, hired: dict | None = None, patented: dict | None = None, spread: dict | None = None, short: dict | None = None, young: dict | None = None) -> dict:
    out: dict = {"activity_log": activity[:20], "earlier_supervisor_checks": [
        {k: h.get(k) for k in ("at", "fail", "unknown", "problems", "restarted", "verdict")} for h in (previous or {}).get("history", [])[:7]]}
    if first and first.get("papers"):
        papers = first["papers"]
        row = lambda r: {k: r.get(k) for k in ("phrase", "name", "kind", "now", "before", "change", "yoy")}
        out["Layer 1"] = {
            "run_at": first["run_at"], "through": papers["through"], "papers_added": first["added"], "note": papers["note"],
            "all_papers": next(c for c in papers["categories"] if c["code"] == "ALL")["periods"],
            "rising": {p: [row(r) for r in papers["keywords"][p]["rising"][:8]] for p in papers["keywords"]},
            "falling_month": [row(r) for r in papers["keywords"]["month"]["falling"][:5]],
            "verdicts": [{"name": r["name"], "tag": r["tag"], "level": r["level"], "note": r["note"],
                          "final": r["final"] and {k: v for k, v in r["final"].items() if k in ("is_signal", "reason") or k == "stage" and r["final"]["is_signal"]},
                          "counts": [e["text"] for e in r["evidence"] if e["kind"] == "count"]} for r in first["checked"].values()]}
    if filed:
        out["Filings"] = {"run_at": filed["run_at"], "sources": filed["sources"], "collected": filed["collected"], "judged": filed["judged"], "days": filed["days"][:7],
                          "highlights": [{k: h[k] for k in ("company", "form", "date", "topic", "what", "importance", "quote")} for h in filed["highlights"][:15]]}
    if short and short.get("bottlenecks"):
        out["Layer 4"] = {k: short[k] for k in ("run_at", "sources", "numbers", "filings", "news", "note")} | {
            "how_to_read": f"These are the first {min(15, len(short['bottlenecks']))} of {len(short['bottlenecks'])} rows. Each row shows at most 2 numbers, 3 companies and 3 reports of those it has. companies_in_all is the real count. Most texts do not say if a shortage grows, "
                           "so evidence_by_direction has no_direction_given, and way follows only those that do say. So way can be worse while most evidence gives no direction. In filings, read and found count this run, and older answers are kept.", "bottlenecks": [
            {k: b[k] for k in ("name", "plain", "places", "way") if k in b} | {"companies_in_all": b["said_by"], "reports_in_all": len(b["news"]),
             "evidence_by_direction": {("no_direction_given" if w == "steady" else w): n for w, n in (b.get("voices") or {}).items()}} | {"numbers": [{k: v for k, v in n.items() if k != "line"} for n in b["numbers"][:2]],
             "companies": [{k: c[k] for k in ("company", "item", "side", "quote")} for c in b["companies"][:3]], "news": [{k: n[k] for k in ("item", "says", "date", "title")} for n in b["news"][:3]],
             "solvers": [s["name"] for s in b["solvers"]], "next": [n["item"] for n in (b["note"] or {}).get("next", [])]} for b in short["bottlenecks"][:15]]}
    if spread and spread.get("topics"):
        out["Layer 2"] = {"run_at": spread["run_at"], "through": spread["through"], "sources": spread["sources"], "failed_experts": [e["name"] for e in spread["experts"] if e["status"] != "ok"],
                          "topics": [{k: t[k] for k in ("name", "kind", "plain", "score", "parts", "stage", "streak", "joined", "people", "expert_count", "wikipedia", "builders", "gates", "signal", "jackpot")} for t in spread["topics"][:20]]}
    if patented and patented.get("keywords"):
        out["Patents"] = {"run_at": patented["run_at"], "sources": patented["sources"], "through": patented["through"],
                          "rising_this_month": [{k: r.get(k) for k in ("name", "plain", "now", "before", "change", "yoy", "who", "one")} | {"in_papers": r.get("in_papers") and r["in_papers"]["change"]} for r in patented["keywords"]["month"]["rising"][:12]]}
    if hired and hired.get("postings"):
        out["Hiring"] = {"how_to_read": "month.now and month.before are averages of four weeks. The checks compare the value of one day, so the two differ.", "run_at": hired["run_at"], "sources": hired["sources"], "through": hired["postings"]["through"],
                         "occupations": [{"name": r["name"], "month": r["periods"]["month"], "record": r["record"]} for r in hired["postings"]["rows"] if r["record"] or r["name"] == "All postings"],
                         "openings": hired["openings"] and {"month": hired["openings"]["month"], "total": hired["openings"]["rows"][0]["openings"]}}
    if raised and raised.get("industries"):
        out["Funding"] = {"run_at": raised["run_at"], "sources": raised["sources"], "collected": raised["collected"], "looked_up": raised["looked_up"], "through": raised["through"],
                          "all_companies": next((i["periods"] for i in raised["industries"] if i["name"] == "All companies"), None),
                          "highlights": [{k: h[k] for k in ("name", "state", "industry", "founded", "date", "sold", "why", "usual", "note")} for h in raised["highlights"][:15]]}
    if third:
        out["Layer 3"] = {"run_at": third["run_at"], "sources": third["sources"], "latest_month": (third.get("census") or {}).get("latest_month")}
    if young:
        out["Startups"] = {"how_to_read": "Thousands of companies are only listed. Researched ones have a page. `not_found` means that no page was surely about the company, which is an honest answer. `lost` rows failed the proof and are not shown.",
                           "run_at": young["run_at"], "sources": young["sources"], "count": young["count"], "followed": len(young["followed"]), "places": young["slots"], "did": young["did"]}
    if latest:
        out["Weekly report"] = {"how_to_read": "A record of the moment in written_at. Layers that ran later may show other numbers, and that is not a problem. In reports written before December 28, 2026, evidence with 'no clear change' is evidence that gives no direction."} | {k: latest[k] for k in ("id", "through", "written_at", "headline", "summary", "check")}
    return out


def verdict(notes: Notes, claims: dict, claude) -> dict:
    """Claude's decision. Code keeps it inside its limits."""
    proven = any(r["status"] == FAIL for r in notes.rows)
    if claude is None:
        return {"by": None, "verdict": CAREFUL, "summary": "Claude was not available, so only the measured checks below were made.", "findings": [], "orders": []}
    try:
        reply = claude.ask(load_prompt("supervisor_verdict"), f"<checks>\n{json.dumps(notes.rows, ensure_ascii=False)}\n</checks>\n"
                           f"<claims>\n{json.dumps(claims, ensure_ascii=False)}\n</claims>", 16_000)
        raw = json.loads(re.search(r"\{.*\}", reply.text, re.S)[0])
        names = {*AGENTS, "Cross-check", "Activity log", "Budget", "Database", "Memos"}
        findings = [{"agent": f["agent"], "problem": str(f["problem"])[:300], "serious": f.get("serious") is True}
                    for f in raw["findings"] if f.get("agent") in names and f.get("problem")]
        orders = [{"agent": o["agent"], "why": str(o.get("why", ""))[:160]} for o in raw.get("orders") or [] if o.get("agent") in AGENTS]  # a smaller model leaves an empty list out
        out = {"by": reply.model, "verdict": raw["verdict"], "summary": str(raw["summary"])[:700], "findings": findings, "orders": orders}
        if out["verdict"] not in (TRUST, CAREFUL, DO_NOT):
            raise ValueError("unknown verdict")
    except Exception as e:  # a silent supervisor must be visible, not a crash
        print(f"::warning title=Claude's verdict::{type(e).__name__} {str(e)[:150]}")
        return {"by": None, "verdict": CAREFUL, "summary": f"Claude gave no usable verdict ({type(e).__name__}), so only the measured checks below were made.", "findings": [], "orders": []}
    if out["verdict"] == TRUST and (proven or any(f["serious"] for f in findings)):
        out["verdict"] = CAREFUL
    for f in findings:
        if f["serious"]:
            notes.add(f["agent"], "Claude found a problem", FAIL, f["problem"])
    return out


def summary(notes: Notes, now: datetime, previous: dict | None, restarted: list[str], decision: dict | None = None) -> dict:
    count = {s: sum(r["status"] == s for r in notes.rows) for s in (PASS, FAIL, UNKNOWN, WAITING)}
    at = now.isoformat(timespec="seconds")
    problems = [f"{r['agent']}: {r['check']}" for r in notes.rows if r["status"] == FAIL]
    day = {"at": at, **count, "problems": problems, "restarted": restarted, "verdict": (decision or {}).get("verdict"), "by": (decision or {}).get("by")}
    return {"at": at, **count, "restarted": restarted, "decision": decision, "checks": notes.rows, "history": [day, *(previous or {}).get("history", [])][:90]}


def restart(late: list[str], github, previous: dict | None, now: datetime) -> list[str]:
    """Starts a missed agent again, at most once a day each, so a broken agent cannot loop."""
    done = {a for h in (previous or {}).get("history", []) if when(h["at"]) > now - timedelta(hours=20) for a in h["restarted"]}
    started = []
    for agent in late:
        if agent in done:
            continue
        try:
            github.start(AGENTS[agent][0])
            started.append(agent)
        except SourceError as e:
            print(f"Could not start {agent}: {e}")
    return started


def from_environment() -> GitHub:
    token, repository = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if not token or not repository:
        raise SystemExit("The supervisor runs on GitHub, because it needs GitHub's record of runs")
    return GitHub(token, repository)
