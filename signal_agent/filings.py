"""Reads every new 8-K, 10-Q, 10-K and S-1, and picks out the ones that report something real.

Code finds the keywords. Gemini reads what code found. Claude reads what Gemini would show, without
seeing its answer. A filing is shown only if both see an event and the quoted words are in the filing.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .budget import BudgetExceeded
from .crosscheck import Candidate, load_prompt, quote_exists
from .models import ModelError
from .report import _numbers
from .web import SourceError, contact, fetch, fetch_start

TOPICS = Path(__file__).parent / "filing_topics.json"
BASE = "https://www.sec.gov/Archives"
FORMS = ("8-K", "10-Q", "10-K", "S-1")
DAYS_BACK, SHOWN_DAYS = 10, 45
OLD_DAYS = 45         # an older event is background, not news
PAUSE = 0.15          # SEC allows ten requests a second
READ_LIMIT = 12_000_000  # bytes. The main document and press releases come first.
JUDGED_A_RUN, BATCH = 400, 8
LEVELS = {"low": 0, "medium": 1, "high": 2}


def topics() -> list[dict]:
    return json.loads(TOPICS.read_text())


def version(topic: dict) -> str:
    return hashlib.sha256(json.dumps(sorted(p.lower() for p in topic["phrases"])).encode()).hexdigest()[:10]


def quarter(d: date) -> str:
    return f"{BASE}/edgar/daily-index/{d.year}/QTR{(d.month - 1) // 3 + 1}"


def listed_days(start: date, end: date, get=fetch) -> list[date]:
    """Days for which SEC has published its list. It has none for weekends and holidays."""
    found = set()
    for folder in sorted({quarter(start), quarter(end)}):
        try:
            names = [i["name"] for i in json.loads(get(f"{folder}/index.json"))["directory"]["item"]]
        except (ValueError, KeyError, TypeError) as e:
            raise SourceError("SEC day list had an unknown layout") from e
        for n in names:
            m = re.fullmatch(r"master\.(\d{4})(\d\d)(\d\d)\.idx", n)
            if m:
                found.add(date(*map(int, m.groups())))
    return sorted(d for d in found if start <= d <= end)


def read_index(d: date, get=fetch) -> list[dict]:
    out = {}
    for line in get(f"{quarter(d)}/master.{d:%Y%m%d}.idx").decode("latin-1").splitlines():
        part = line.split("|")
        if len(part) != 5 or part[2] not in FORMS:
            continue
        number = part[4].rsplit("/", 1)[-1].removesuffix(".txt")
        # A filing by several companies is listed once for each of them.
        out.setdefault(number, {"id": number, "cik": part[0], "company": part[1].strip(), "form": part[2], "date": d.isoformat(), "path": part[4]})
    if not out:
        raise SourceError(f"SEC list for {d} had no filings of the usual kinds")
    return list(out.values())


def documents(raw: str) -> list[dict]:
    """The filing itself and its press releases. Contracts, data files and pictures are left out."""
    out = []
    for block in raw.split("<DOCUMENT>")[1:]:
        kind = re.search(r"<TYPE>([^\s<]+)", block)
        name = re.search(r"<FILENAME>([^\s<]+)", block)
        body = block.partition("<TEXT>")[2]
        if not kind or not name or not (kind[1] in FORMS or kind[1].startswith("EX-99")):
            continue
        body = re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", body)
        body = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body)))
        out.append({"name": name[1], "text": body})
    return out


def pattern(phrase: str) -> re.Pattern:
    words = [re.escape(w) for w in re.split(r"[\s\-]+", phrase.strip()) if w]
    return re.compile(r"(?<![A-Za-z0-9])" + r"[\s\-]+".join(words) + r"(?:s|es)?(?![A-Za-z0-9])", re.I)


def find(docs: list[dict], wanted: list[dict], form: str, each: int = 2, width: int = 280) -> list[dict]:
    """Up to `each` passages for every topic. Quarterly and yearly reports repeat stock warnings, so there a passage needs a number."""
    out = []
    for t in wanted:
        n, ends = 0, {}
        for doc in docs:
            for phrase in t["phrases"]:
                for m in pattern(phrase).finditer(doc["text"]):
                    a, b = max(0, m.start() - width), min(len(doc["text"]), m.end() + width)
                    text = doc["text"][a:b].strip()
                    if n >= each or m.start() < ends.get(doc["name"], -1) or form != "8-K" and not re.search(r"\d", text):
                        continue
                    ends[doc["name"]] = b
                    n += 1
                    out.append({"topic": t["id"], "phrase": phrase, "doc": doc["name"], "text": text})
    return out


def collect(today: date, store, get=fetch, read=fetch_start, sleep=time.sleep) -> dict:
    """Stores every filing, and the passages with keywords. A new keyword is searched in the last days too."""
    if get is fetch and not contact():
        raise SourceError("SEC needs a contact address: add the secret CONTACT_EMAIL")
    current, new, unread = topics(), 0, 0
    for d in listed_days(today - timedelta(days=DAYS_BACK), today, get):
        done = store.day(d.isoformat()) or {"topics": {}}
        wanted = [t for t in current if done["topics"].get(t["id"]) != version(t)]
        if not wanted:
            continue
        sleep(PAUSE)
        rows, lost = read_index(d, get), 0
        known = store.ids(d.isoformat())
        for r in rows:
            sleep(PAUSE)
            try:
                docs = documents(read(f"{BASE}/{r['path']}", READ_LIMIT).decode("utf-8", "replace"))
            except SourceError:
                lost += 1
                continue
            store.save(r, find(docs, wanted, r["form"]), [t["id"] for t in wanted])
        new += sum(r["id"] not in known for r in rows)
        unread += lost
        if lost > len(rows) * 0.1:
            raise SourceError(f"{lost} of {len(rows)} filings of {d} could not be read")
        store.save_day(d.isoformat(), {"filings": len(rows), "unread": lost, "topics": {t["id"]: version(t) for t in current}})
        print(f"{d}: {len(rows)} filings, {lost} unread", flush=True)
    return {"new": new, "unread": unread}


def ask(model, rows: list[dict], names: dict[str, str]) -> dict[str, dict]:
    """{filing id: answer}. Answers with a wrong topic, a quote that is not there or an unknown number are refused."""
    content = json.dumps([{"id": r["id"], "company": r["company"], "form": r["form"], "filed": r["date"],
                           "topics": {p["topic"]: names[p["topic"]] for p in r["passages"] if p["topic"] in names},
                           "passages": [p["text"] for p in r["passages"] if p["topic"] in names]} for r in rows], ensure_ascii=False)
    text = model.ask(load_prompt("filings"), f"<filings>\n{content}\n</filings>", 4096).text
    try:
        answers = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()))["rows"]
        answers = {a["id"]: a for a in answers if isinstance(a, dict) and "id" in a}
    except (ValueError, KeyError, TypeError) as e:
        raise ModelError("Filing reply was not valid JSON") from e
    out = {}
    for r in rows:
        a = answers.get(r["id"])
        if a is None or not isinstance(a.get("event"), bool):
            continue
        if not a["event"]:
            out[r["id"]] = {"event": False}
            continue
        evidence = [{"kind": "filing", "text": p["text"]} for p in r["passages"]]
        quote, what = str(a.get("quote", "")), str(a.get("what", "")).strip()
        numbers = _numbers(" ".join(p["text"] for p in r["passages"]))
        # Companies repeat old deals in new filings. The date says so even when the model does not.
        dated = re.fullmatch(r"\d{4}-\d\d-\d\d", str(a.get("when", "")))
        old = bool(dated) and dated[0] < (date.fromisoformat(r["date"]) - timedelta(days=OLD_DAYS)).isoformat()
        good = (not old and a.get("topic") in {p["topic"] for p in r["passages"]} and a.get("importance") in LEVELS and what
                and quote_exists(quote, Candidate("", "", evidence)) and _numbers(what) <= numbers)
        out[r["id"]] = {"event": True, "topic": a["topic"], "what": what[:300], "importance": a["importance"], "quote": quote} if good \
            else {"event": False, "refused": True}
    return out


def judge(store, first, second, since: str, names: dict[str, str]) -> dict:
    """Gemini reads all. Claude reads only what Gemini would show, and does not see its answer."""
    rule = hashlib.sha256(load_prompt("filings").encode()).hexdigest()[:8]
    store.reopen(since, rule)  # what was judged under an older prompt is judged again
    waiting = store.waiting(since, JUDGED_A_RUN)
    count = {"read": 0, "shown": 0, "failed": 0, "left": max(0, store.count_waiting(since) - len(waiting))}
    for i in range(0, len(waiting), BATCH):
        batch = waiting[i:i + BATCH]
        try:
            a = ask(first, batch, names)
            maybe = [r for r in batch if a.get(r["id"], {}).get("event") and a[r["id"]]["importance"] != "low"]
            b = ask(second, maybe, names) if maybe else {}
        except (ModelError, BudgetExceeded) as e:
            print(f"Not judged: {type(e).__name__} {str(e)[:100]}")
            count["failed"] += len(batch)
            if isinstance(e, BudgetExceeded):
                count["failed"] += max(0, len(waiting) - i - BATCH)
                break
            continue
        for r in batch:
            x, y = a.get(r["id"]), b.get(r["id"])
            if x is None or r in maybe and y is None:
                count["failed"] += 1  # no usable answer: it stays in line for the next run
                continue
            shown = bool(y and y["event"] and y["importance"] != "low" and x["topic"] == y["topic"])
            level = min(x["importance"], y["importance"], key=LEVELS.get) if shown else None
            store.judged(r["id"], {"rule": rule, "shown": shown, "importance": level, "gemini": x, "claude": y})
            count["read"] += 1
            count["shown"] += shown
    return count


def short_name(company: str) -> str:
    """"CAPITAL ONE FINANCIAL CORP" is "capital one", which is how the other side writes it."""
    words = [w for w in re.findall(r"[a-z0-9.&]+", company.lower().split("/")[0])
             if w.strip(".") not in {"inc", "corp", "co", "ltd", "llc", "plc", "lp", "the", "group", "holdings", "holding", "company", "corporation",
                                     "trust", "international", "technologies", "financial", "enterprises", "communications", "sa", "nv", "class", "and"}]
    return " ".join(words[:2]).strip(".")


def join_deals(rows: list[dict], days: int = 7) -> list[dict]:
    """Both sides of a deal file it, and one company may file it twice. That is one event."""
    out: list[dict] = []
    for r in rows:
        name = short_name(r["company"])
        for k in out:
            near = abs((date.fromisoformat(k["date"]) - date.fromisoformat(r["date"])).days) <= days
            other = short_name(k["company"])
            both = len(name) > 3 and len(other) > 3 and (name in k["what"].lower() + k["second"].lower() and other in r["what"].lower() + r["second"].lower())
            if near and k["topic"] == r["topic"] and (r["company"] in (k["company"], *k["also"]) or both):
                if r["company"] != k["company"] and r["company"] not in k["also"]:
                    k["also"].append(r["company"])
                break
        else:
            out.append(r | {"also": []})
    return out


def publish(store, today: date) -> dict:
    current = {t["id"]: t for t in topics()}
    since = (today - timedelta(days=SHOWN_DAYS)).isoformat()
    rows = []
    for r in store.shown(since):
        a = r["verdict"]["gemini"]
        if a["topic"] not in current:
            continue
        doc = next((p["doc"] for p in r["passages"] if quote_exists(a["quote"], Candidate("", "", [{"kind": "filing", "text": p["text"]}]))), "")
        folder = f"{BASE}/edgar/data/{int(r['cik'])}/{r['id'].replace('-', '')}"
        rows.append({"id": r["id"], "company": r["company"], "form": r["form"], "date": r["date"], "topic": a["topic"], "what": a["what"],
                     "importance": r["verdict"]["importance"], "quote": a["quote"], "second": r["verdict"]["claude"]["what"],
                     "url": f"{folder}/{doc}" if doc else f"{folder}/{r['id']}-index.htm"})
    rows = join_deals(sorted(rows, key=lambda r: (LEVELS[r["importance"]], r["date"]), reverse=True))
    rows.sort(key=lambda r: (r["date"], LEVELS[r["importance"]]), reverse=True)
    return {"topics": [{k: t[k] for k in ("id", "name", "phrases")} for t in current.values()], "days": store.days(since), "highlights": rows}


def official_items(raw: str) -> list[str]:
    """The names SEC gives to what an 8-K reports, from the header of the filing. The one about attachments says nothing."""
    head = raw.partition("<DOCUMENT>")[0]
    names = [html.unescape(n).strip() for n in re.findall(r"(?m)^ITEM INFORMATION:[ \t]*(.+)$", head)]
    return [n for n in dict.fromkeys(names) if n and n.lower() != "financial statements and exhibits"]


def add_items(rows: list[dict], previous: dict | None, read=fetch_start, sleep=time.sleep) -> None:
    """Only listed 8-Ks are opened, and each only once. `items` is None if SEC could not be read, and the next run tries again."""
    known = {h["id"]: h["items"] for h in (previous or {}).get("highlights", []) if h.get("items") is not None}
    for r in rows:
        if r["form"] != "8-K" or r["id"] in known:
            r["items"] = known.get(r["id"], [])
            continue
        sleep(PAUSE)
        try:
            r["items"] = official_items(read(f"{r['url'].rsplit('/', 1)[0]}/{r['id']}.txt", 60_000).decode("utf-8", "replace"))
        except SourceError:
            r["items"] = None


def run(previous: dict | None, store, first=None, second=None, now: datetime | None = None, get=fetch, read=fetch_start, sleep=time.sleep) -> dict:
    now = now or datetime.now(timezone.utc)
    today, at = now.date(), now.isoformat(timespec="seconds")
    out: dict = {"run_at": at, "sources": {}}
    try:
        out["collected"] = collect(today, store, get, read, sleep)
        out["sources"]["filings"] = {"status": "ok", "checked_at": at}
    except SourceError as e:
        out["collected"] = {"new": 0, "unread": 0}
        out["sources"]["filings"] = {"status": "source_error", "message": str(e)[:200],
                                     "checked_at": (previous or {}).get("sources", {}).get("filings", {}).get("checked_at")}
    since = (today - timedelta(days=DAYS_BACK + 5)).isoformat()
    names = {t["id"]: t["name"] for t in topics()}
    out["judged"] = judge(store, first, second, since, names) if first and second else {"read": 0, "shown": 0, "failed": store.count_waiting(since), "left": 0}
    out |= publish(store, today)
    add_items(out["highlights"], previous, read, sleep)
    return out


class MongoFilings:
    """One small document per filing. Passages are kept only where a keyword was found."""

    def __init__(self, db):
        self.c, self.d = db.filings, db.filing_days
        self.c.create_index([("date", 1), ("state", 1)])

    def day(self, day: str) -> dict | None:
        return self.d.find_one({"_id": day})

    def save_day(self, day: str, data: dict) -> None:
        self.d.replace_one({"_id": day}, data, upsert=True)

    def days(self, since: str) -> list[dict]:
        found = {r["_id"]["date"]: r for r in self.c.aggregate([{"$match": {"date": {"$gte": since}, "passages": {"$exists": True}}}, {"$group": {
            "_id": {"date": "$date"}, "matched": {"$sum": 1}, "shown": {"$sum": {"$cond": ["$verdict.shown", 1, 0]}}}}])}
        return [{"date": d["_id"], "filings": d["filings"], "unread": d["unread"], "matched": found.get(d["_id"], {}).get("matched", 0),
                 "shown": found.get(d["_id"], {}).get("shown", 0)} for d in self.d.find({"_id": {"$gte": since}}).sort("_id", -1)]

    def ids(self, day: str) -> set[str]:
        return {d["_id"] for d in self.c.find({"date": day}, {"_id": 1})}

    def save(self, row: dict, passages: list[dict], searched: list[str]) -> None:
        self.c.update_one({"_id": row["id"]}, {"$set": {k: row[k] for k in ("cik", "company", "form", "date", "path")}}, upsert=True)
        old = (self.c.find_one({"_id": row["id"]}, {"passages": 1}) or {}).get("passages", [])
        merged = [p for p in old if p["topic"] not in searched] + passages
        if merged and merged != old:
            self.c.update_one({"_id": row["id"]}, {"$set": {"passages": merged, "state": "waiting"}, "$unset": {"verdict": ""}})
        elif old and not merged:
            self.c.update_one({"_id": row["id"]}, {"$unset": {"passages": "", "state": "", "verdict": ""}})

    def _rows(self, query: dict, limit: int = 0) -> list[dict]:
        return [r | {"id": r["_id"]} for r in self.c.find(query).sort("date", -1).limit(limit)]

    def waiting(self, since: str, limit: int) -> list[dict]:
        return self._rows({"date": {"$gte": since}, "state": "waiting"}, limit)

    def count_waiting(self, since: str) -> int:
        return self.c.count_documents({"date": {"$gte": since}, "state": "waiting"})

    def reopen(self, since: str, rule: str) -> None:
        self.c.update_many({"date": {"$gte": since}, "state": "judged", "verdict.rule": {"$ne": rule}}, {"$set": {"state": "waiting"}, "$unset": {"verdict": ""}})

    def judged(self, number: str, verdict: dict) -> None:
        self.c.update_one({"_id": number}, {"$set": {"verdict": verdict, "state": "judged"}})

    def shown(self, since: str) -> list[dict]:
        return self._rows({"date": {"$gte": since}, "verdict.shown": True})


def change_topic(action: str, name: str, words: str) -> str:
    """Adds, replaces or removes a keyword group. Returns what was done, for the log."""
    name, rows = re.sub(r"\s+", " ", name).strip(), topics()
    number = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not number or len(name) > 60:
        raise ValueError("Give the group a name of 1 to 60 characters, in English letters")
    if action == "remove":
        if not any(t["id"] == number for t in rows):
            raise ValueError(f"There is no group called {name}")
        rows = [t for t in rows if t["id"] != number]
        if not rows:
            raise ValueError("The last group cannot be removed")
        done = f"Removed {name}"
    else:
        phrases = list(dict.fromkeys(re.sub(r"\s+", " ", w).strip() for w in words.split(",") if w.strip()))
        if not phrases or len(phrases) > 30 or any(not 3 <= len(p) <= 60 or not re.search(r"[A-Za-z0-9]", p) for p in phrases):
            raise ValueError("Give 1 to 30 keywords, separated by commas, each 3 to 60 characters long")
        old = next((t for t in rows if t["id"] == number), None)
        if old:
            old["phrases"] = list(dict.fromkeys(old["phrases"] + phrases))
            done = f"Added to {old['name']}: {', '.join(phrases)}"
        else:
            rows.append({"id": number, "name": name, "phrases": phrases})
            done = f"New group {name}: {', '.join(phrases)}"
    TOPICS.write_text("[\n" + ",\n".join(" " + json.dumps(t, ensure_ascii=False) for t in rows) + "\n]\n")
    return done
