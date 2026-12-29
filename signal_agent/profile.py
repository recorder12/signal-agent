"""One startup in depth: what it does, its rounds, people, vision, rivals and news. Then a look every week for what is new.

Claude searches. It must copy the words that prove each row, code opens the page and looks for them, and Gemini reads
claim and quote side by side. A row that fails is thrown away. A page that refuses robots is marked, never worked around.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone

from .budget import BudgetExceeded
from .companies import plain
from .crosscheck import load_prompt
from .filings import BASE
from .models import ModelError, Rejected
from .report import _json, _numbers
from .startups import area
from .web import SourceError, fetch_start

SLOTS = 50                       # companies that are followed
EARLY = {"pre-seed", "seed", "series a", "angel", "pre-series a", "seed extension", "series seed", "seed+", "seed ii"}
EARLY_USD = 25_000_000           # more than this in two years is no longer Seed to Series A, if no page names the round
# Lists of companies that copy from each other. Without an open page they prove no round.
DIRECTORIES = {"dealroom.co", "crunchbase.com", "pitchbook.com", "tracxn.com", "preqin.com", "cbinsights.com", "startuphub.ai", "zoominfo.com", "rocketreach.co", "owler.com", "wellfound.com", "getlatka.com", "leadiq.com"}
GONE = {"acquired", "closed", "listed"}
KINDS = {"raise", "product", "customer", "people", "partner", "legal", "acquired", "closed", "listed", "other"}
LOOK_DAYS, AGAIN_DAYS, RETRY_DAYS = 7, 90, 45
RESEARCH_A_RUN, LOOKS_A_RUN = 8, 12
SHARE_USD = 5.0                  # of Claude's $25 a month. AI's Picks may use up to $11 (picks.py). The rest is for the other agents and for memos.
STOP_AT = 0.9                    # and nothing here runs in the last tenth of the month's budget
TASKS = ("startup", "startup_news")
PAGES, PAGE_BYTES = 16, 1_500_000
SEEN, CLOSED = "seen", "closed"  # the quote stands on the page, or the page could not be opened


NOTHING = re.compile(r"\bnot (?:stated|known|clear|found|disclosed|specified)\b|\bno page\b|\bunknown\b|\bunclear\b", re.I)
ROUND = re.compile(r"\b(series [a-h]|pre-seed|seed)\b(?! (?:investor|extension|stage))", re.I)
TOLD = re.compile(r"\bform d\b|\bsec\b", re.I)


# ---- pages ------------------------------------------------------------------

def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", html.unescape(text).lower().replace("’", "").replace("'", "").replace(",", ""))


class Pages:
    """Opens each page once. None means that it could not be read."""

    def __init__(self, get=fetch_start, most: int = PAGES):
        self.get, self.most, self.kept = get, most, {}

    def text(self, url: str) -> str | None:
        if url not in self.kept:
            self.kept[url] = None
            if len(self.kept) <= self.most and urllib.parse.urlsplit(url).scheme == "https" and not url.lower().endswith(".pdf"):
                try:
                    raw = self.get(url, PAGE_BYTES, 25).decode("utf-8", "replace")
                    body = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", raw, flags=re.S | re.I)))
                    # Many sites keep their text only in a script or in the description of the page.
                    more = " ".join(re.findall(r'content="([^"]{40,2000})"', raw)) + " " + " ".join(re.findall(r'"((?:[^"\\]|\\.){40,4000})"', raw)[:400])
                    self.kept[url] = body + " \n " + html.unescape(more) if len(words(body)) + len(words(more)) >= 60 else None
                except (SourceError, OSError, ValueError):
                    pass
        return self.kept[url]


def stands(quote: str, text: str) -> bool:
    """The quote is on the page. Punctuation may differ, and one word in eight may be lost to the layout of the page."""
    q, page = words(quote), words(text)
    if len(q) < 4:
        return False
    if " ".join(q) in " ".join(page):
        return True
    need, wide, want = len(q) * 7 / 8, len(q) + 6, set(q)
    if len(q) < 8:
        return False
    return any(sum(w in window for w in q) >= need for i in range(0, max(1, len(page) - len(q) + 1), 2) if page[i] in want or page[min(i + 1, len(page) - 1)] in want for window in (set(page[i:i + wide]),))


def holds(amount, quote: str) -> bool:
    """The amount is in the quote, written as 12,000,000 or 12 million or 12M."""
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return False
    return amount > 0 and bool({f"{amount / d:g}" for d in (1, 1e3, 1e6, 1e9)} & (_numbers(quote) | _numbers(re.sub(r"(?<=\d)(?=[a-zA-Z])", " ", quote))))


# ---- the SEC form ---------------------------------------------------------

def form_url(cik: str, number: str) -> str:
    return f"{BASE}/edgar/data/{cik}/{number.replace('-', '')}/{number}-index.htm"


def officers(f: dict, get=fetch_start) -> list[dict]:
    """The people whom the company itself named to the SEC, with their role. Their addresses in the form are not read."""
    if not f["cik"] or not f["raises"]:
        return []
    number = f["raises"][0]["id"]
    text = get(f"{BASE}/edgar/data/{f['cik']}/{number.replace('-', '')}/primary_doc.xml", 2_000_000).decode("utf-8", "replace")
    one = lambda tag, part: html.unescape((re.search(rf"<{tag}>\s*([^<]*?)\s*</{tag}>", part) or [None, ""])[1])
    out = []
    for part in re.findall(r"<relatedPersonInfo>(.*?)</relatedPersonInfo>", text, re.S)[:12]:
        name = " ".join(x for x in (one("firstName", part), one("lastName", part)) if x and x not in ("-", "N/A"))
        if name:
            out.append({"name": name.title() if name in (name.upper(), name.lower()) else name, "roles": re.findall(r"<relationship>\s*([^<]*?)\s*</relationship>", part)[:3]})
    return out


def same_person(a: str, b: str) -> bool:
    a, b = words(a), words(b)
    return bool(a and b) and a[-1] == b[-1] and (a[0] == b[0] or a[0][:3] == b[0][:3])


# ---- searching ---------------------------------------------------------------

def searching(model, prompt: str, question: str, searches: int, room: int, sleep=time.sleep):
    try:
        return model.search(load_prompt(prompt), question, searches, room)
    except Rejected as e:
        if "HTTP 429" not in str(e):
            raise
        sleep(65)  # The limit is per minute, and pages found in a search count.
        return model.search(load_prompt(prompt), question, searches, room)


def _text(v, most: int) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:most]


def _link(v) -> str:
    v = str(v or "").strip()
    return v if re.match(r"https?://[\w.-]+\.\w+", v) and len(v) < 500 else ""


def _day(v) -> str:
    v = str(v or "").strip()
    return v if re.fullmatch(r"20\d\d(-[01]\d(-[0-3]\d)?)?", v) else ""


class Proof:
    """Collects rows, and lets through only those whose quote is on the page and supports the claim."""

    def __init__(self, pages: Pages, found: dict[str, str]):
        self.pages, self.found, self.rows, self.lost, self.second = pages, found, [], [], True

    def add(self, where: str, claim: str, raw: dict, keep: dict) -> None:
        url, quote = _link(raw.get("url")), _text(raw.get("quote"), 400)
        if not claim or not url or len(words(quote)) < 4:
            return
        if url not in self.found:  # It may only name pages that the search found.
            self.lost.append(f"{where}: the page was not among the results")
            return
        self.rows.append({"where": where, "claim": claim, "quote": quote, "url": url, "title": self.found[url][:140], "keep": keep})

    def check(self, company: dict, second) -> list[dict]:
        good = []
        for r in self.rows:
            text = self.pages.text(r["url"])
            if text is None:
                good.append(r | {"state": CLOSED})
            elif stands(r["quote"], text):
                good.append(r | {"state": SEEN})
            else:
                self.lost.append(f"{r['where']}: the quote is not on the page")
        if good and second:
            try:
                body = json.dumps([{"n": i, "claim": r["claim"], "quote": r["quote"], "page": r["title"]} for i, r in enumerate(good)], ensure_ascii=False)
                raw = _json(second.ask(load_prompt("startup_check"), f"<company>\n{json.dumps(company, ensure_ascii=False)}\n</company>\n<rows>\n{body}\n</rows>", 6000).text)
                bad = {x["n"]: _text(x.get("why"), 120) for x in raw["unsupported"] if isinstance(x, dict) and isinstance(x.get("n"), int)}
                self.lost += [f"{good[n]['where']}: {why}" for n, why in bad.items() if 0 <= n < len(good)]
                good = [r for i, r in enumerate(good) if i not in bad]
            except (ModelError, BudgetExceeded, KeyError, TypeError):
                self.second = False
        else:
            self.second = bool(second)
        return good


def _event(x: dict) -> dict | None:
    title, when = _text(x.get("title"), 140), _day(x.get("date"))
    return {"date": when, "kind": x.get("kind") if x.get("kind") in KINDS else "other", "title": title} if title and when else None


def _more(x: dict, found: dict[str, str]) -> list[str]:
    return [u for u in dict.fromkeys(_link(v) for v in (x.get("more") if isinstance(x.get("more"), list) else [])) if u in found and u != x.get("url")][:6]


def facts_of(f: dict, people: list[dict]) -> dict:
    return {k: v for k, v in {"name": f["name"], "legal_name": f["legal"], "city": f["city"], "state": area(f["state"]), "year_of_incorporation": f["founded"] or None, "industry_on_the_form": f["industry"],
                              "raises_told_to_the_sec": [{"date": r["date"], "sold_usd": r["sold"]} for r in f["raises"][:5]], "officers_and_directors_on_the_form": people,
                              "y_combinator": f["yc"] and {"batch": f["yc"]["batch"], "says": f["about"] or f["does"]}, "website": f["website"],
                              "us_research_grants": f["grants"] and {k: f["grants"][k] for k in ("count", "usd", "agency", "title")}}.items() if v}


def research(f: dict, model, second, today: date, get=fetch_start, sleep=time.sleep) -> dict:
    """The whole profile, or {"found": False}. Anything that has no proof is missing from it."""
    try:
        people = officers(f, get)
    except SourceError:
        people = []
    reply, found = searching(model, "startup", json.dumps(facts_of(f, people) | {"today": today.isoformat()}, ensure_ascii=False), 8, 12_000, sleep)
    raw = _json(reply.text)
    if raw.get("found") is not True:
        return {"found": False, "at": today.isoformat(), "why": _text(raw.get("why"), 200)}
    pages = Pages(get)
    p, rows = Proof(pages, found), lambda k: [x for x in (raw.get(k) or []) if isinstance(x, dict)] if isinstance(raw.get(k), list) else []
    for k in ("problem", "customers"):
        x = raw.get(k) if isinstance(raw.get(k), dict) else {}
        p.add(k, _text(x.get("text"), 260), x, {"text": _text(x.get("text"), 260)})
    for x in rows("rounds")[:8]:
        name, amount = _text(x.get("name"), 40), x.get("amount_usd") if holds(x.get("amount_usd"), str(x.get("quote"))) else None
        lead, others = _text(x.get("lead"), 80), [_text(i, 80) for i in x.get("investors") or [] if _text(i, 80)][:10] if isinstance(x.get("investors"), list) else []
        if name:
            p.add("rounds", f"Raised {name}" + (f", ${float(amount):,.0f}" if amount else "") + (f", led by {lead}" if lead else ""), x, {"name": name, "date": _day(x.get("date")), "amount": int(float(amount)) if amount else None, "lead": lead, "investors": [i for i in others if i != lead]})
    for x in rows("people")[:6]:
        name, role = _text(x.get("name"), 80), _text(x.get("role"), 80)
        if name and role:
            p.add("people", f"{name} is {role}. {_text(x.get('before'), 220)}".strip(), x, {"name": name, "role": role, "before": _text(x.get("before"), 220), "on_form": any(same_person(name, o["name"]) for o in people)})
    for x in rows("vision")[:4]:
        if _text(x.get("who"), 80):
            p.add("vision", f"{_text(x.get('who'), 80)} says: {_text(x.get('says'), 260)}", x, {"who": _text(x.get("who"), 80), "says": _text(x.get("says"), 260), "date": _day(x.get("date"))})
    for x in rows("rivals")[:8]:
        name = _text(x.get("name"), 80)
        # What the model infers itself is proven only for the rival. The page must say what that firm does.
        p.add("rivals", f"{name}: {_text(x.get('why'), 200)}" if x.get("inferred") is not True else f"{name} does what the quote says", x, {"name": name, "why": _text(x.get("why"), 200), "inferred": x.get("inferred") is True} if name else {})
    for x in rows("related")[:8]:
        name = _text(x.get("name"), 80)
        p.add("related", f"{name}: {_text(x.get('how'), 200)}" if name else "", x, {"name": name, "how": _text(x.get("how"), 200)})
    for x in rows("news")[:14]:
        e = _event(x)
        if e:
            p.add("news", f"{e['date']}: {e['title']}", x, e | {"more": _more(x, found)})
    good = p.check(facts_of(f, people), second)
    weak = [r for r in good if r["where"] in ("rounds", "news") and hearsay(r)]
    p.lost += [f"{r['where']}: only a directory that could not be opened" for r in weak]
    good = [r for r in good if r not in weak]
    part = lambda k: [r["keep"] | {"url": r["url"], "state": r["state"]} for r in good if r["where"] == k]
    site = _link(raw.get("website"))
    how = identity(f, people, site, [(r["url"], pages.text(r["url"])) for r in good if r["state"] == SEEN], site and pages.text(site))
    rounds = sorted(part("rounds"), key=lambda r: r["date"], reverse=True)
    named = next((r for r in rounds if r["date"]), None)
    return {"found": True, "at": today.isoformat(), "id": f["id"], "name": f["name"], "does": "" if NOTHING.search(_text(raw.get("does"), 180)) else _text(raw.get("does"), 180), "website": site, "same": how, "problem": next(iter(part("problem")), None), "customers": next(iter(part("customers")), None),
            "stage": {"name": named["name"], "date": named["date"], "url": named["url"], "state": named["state"]} if named else None, "rounds": rounds, "people": part("people"), "officers": people, "vision": part("vision"),
            "rivals": part("rivals"), "related": part("related"), "events": sorted(part("news"), key=lambda e: e["date"], reverse=True), "not_found": [_text(x, 160) for x in raw.get("not_found") or []][:8] if isinstance(raw.get("not_found"), list) else [],
            "check": {"rows": len(p.rows) + sum("results" in x for x in p.lost), "kept": len(good), "closed": sum(r["state"] == CLOSED for r in good), "second_model": p.second, "lost": p.lost[:20]},
            "quotes": [{"url": r["url"], "quote": r["quote"], "claim": r["claim"][:200]} for r in good if r["state"] == SEEN]}


def hearsay(r: dict) -> bool:
    return r["state"] == CLOSED and ".".join(host(r["url"]).split(".")[-2:]) in DIRECTORIES


def known_enough(p: dict) -> bool:
    """A page about a firm of which nobody can say what it does helps no investor."""
    return bool(p["does"]) and bool(p["website"] or p["problem"] or p["customers"] or p["vision"])


def tidy(p: dict) -> dict:
    """A profile that was written under older rules loses what today's rules refuse."""
    p = p | {"does": "" if NOTHING.search(p["does"]) else p["does"]}
    forms = [e for e in p["events"] if e["title"].startswith("Told the SEC")]
    # Sites that copy SEC forms tell the same event once more.
    copy = lambda e: e not in forms and e["kind"] == "raise" and TOLD.search(e["title"]) and any(close(e["date"], f["date"]) for f in forms)
    rounds, events = [r for r in p["rounds"] if not hearsay(r)], [e for e in p["events"] if not hearsay(e) and not copy(e)]
    named = next((r for r in rounds if r["date"]), None)
    # News can name a newer round than the list of rounds does. The badge must show the newest one that a page names.
    for e in events:
        said = ROUND.search(e["title"]) if e["kind"] == "raise" and e["state"] == SEEN else None
        if said and (not named or e["date"][:7] > named["date"][:7]):
            named = {"name": re.sub(r"series ([a-z])", lambda m: f"Series {m[1].upper()}", said[1].lower()).replace("seed", "Seed") if "pre" not in said[1].lower() else "Pre-seed", "date": e["date"], "url": e["url"], "state": e["state"]}
            break
    return p | {"rounds": rounds, "events": events, "stage": {k: named[k] for k in ("name", "date", "url", "state")} if named else None}


def host(url: str) -> str:
    return urllib.parse.urlsplit(url if "//" in url else f"https://{url}").netloc.lower().removeprefix("www.")


def identity(f: dict, people: list[dict], site: str, read: list[tuple[str, str]], home: str | None) -> str:
    """What proves that the pages speak about the same firm as the public record. Empty if nothing does."""
    if f["website"] and site and host(f["website"]) == host(site):
        return "Its website is the one in the public record." if f["raises"] or f["yc"] or f["grants"] else "Its website is the one that was given with its name."
    texts = [t for _, t in read] + ([home] if home else [])
    for o in people:
        if len(words(o["name"])) >= 2 and any(" ".join(words(o["name"])) in " ".join(words(t)) for t in texts):
            return f"{o['name']}, named in its SEC form, is on the pages used."
    for r in f["raises"]:
        for t in texts:
            if r["sold"] and holds(r["sold"], " ".join(re.findall(r"\$\s?[\d.,]+\s*\w*", t))) and plain(f["name"]) in " ".join(words(t)):
                return "The amount in its SEC form is on the pages used."
    return ""


# ---- every week ----------------------------------------------------------------

def look(p: dict, model, second, today: date, get=fetch_start, sleep=time.sleep) -> tuple[list[dict], list[tuple[int, str]]]:
    """New events since the last look, and new pages about known ones."""
    known = [{"n": i, "date": e["date"], "title": e["title"]} for i, e in enumerate(p["events"][:25])]
    # News is often found late, so the look reaches back three weeks. Known events are not told twice.
    since = max(p["looked"], p["at"])
    question = {"company": p["name"], "does": p["does"], "website": p["website"], "people": [x["name"] for x in p["people"]][:4], "since": (date.fromisoformat(since) - timedelta(days=21)).isoformat(), "today": today.isoformat(), "known": known}
    reply, found = searching(model, "startup_news", json.dumps(question, ensure_ascii=False), 2, 3000, sleep)
    raw, proof = _json(reply.text), Proof(Pages(get, 8), found)
    for x in [x for x in raw.get("events") or [] if isinstance(x, dict)][:8]:
        e = _event(x)
        if e and e["date"][:7] >= question["since"][:7]:
            amount = int(float(x["amount_usd"])) if holds(x.get("amount_usd"), str(x.get("quote"))) else None
            proof.add("news", f"{e['date']}: {e['title']}", x, e | {"more": _more(x, found), "round": _text(x.get("round"), 40), "amount": amount})
    good = proof.check({"name": p["name"], "does": p["does"], "website": p["website"]}, second)
    again = [(x["n"], x["url"]) for x in raw.get("again") or [] if isinstance(x, dict) and isinstance(x.get("n"), int) and 0 <= x["n"] < len(known) and x.get("url") in found]
    return [r["keep"] | {"url": r["url"], "state": r["state"]} for r in good], again


def merge(p: dict, new: list[dict], again: list[tuple[int, str]], today: date) -> list[dict]:
    """Adds events to the profile. Two reports of one event are one row, and its number of pages grows. Returns what is new."""
    for n, url in again:
        e = p["events"][n]
        if url != e["url"] and url not in e.get("more", []):
            e["more"] = (e.get("more", []) + [url])[:12]
    fresh = []
    for e in new:
        same = next((o for o in p["events"] if o["url"] == e["url"] or o["kind"] == e["kind"] and close(o["date"], e["date"]) and alike(o["title"], e["title"])), None)
        if same:
            same["more"] = list(dict.fromkeys(u for u in same.get("more", []) + [e["url"], *e.get("more", [])] if u != same["url"]))[:12]
            continue
        fresh.append(e | {"found": today.isoformat()})
        if e["kind"] == "raise" and e.get("round"):
            p["rounds"].insert(0, {"name": e["round"], "date": e["date"], "amount": e.get("amount"), "lead": "", "investors": [], "url": e["url"], "state": e["state"]})
            p["stage"] = {"name": e["round"], "date": e["date"], "url": e["url"], "state": e["state"]}
    p["events"] = sorted(p["events"] + fresh, key=lambda e: e["date"], reverse=True)[:60]
    p["looked"] = today.isoformat()
    return fresh


def close(a: str, b: str) -> bool:
    if len(a) < 10 or len(b) < 10:
        return a[:7] == b[:7]
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days) <= 10


def alike(a: str, b: str) -> bool:
    small = {"the", "a", "an", "of", "to", "in", "for", "and", "with", "its", "on", "by"}
    a, b = set(words(a)) - small, set(words(b)) - small
    return bool(a and b) and len(a & b) / min(len(a), len(b)) >= 0.5


def from_forms(p: dict, f: dict | None) -> list[dict]:
    """A new Form D of a followed company, straight from the SEC and without a model."""
    out = []
    for r in (f or {}).get("raises", []):
        if r["date"] > p["at"] and form_url(f["cik"], r["id"]) not in {e["url"] for e in p["events"]}:
            out.append({"date": r["date"], "kind": "raise", "title": f"Told the SEC it sold ${r['sold'] / 1e6:,.1f} million of shares or debt", "url": form_url(f["cik"], r["id"]), "state": SEEN, "more": []})
    return out


# ---- which companies ---------------------------------------------------------------

def early(p: dict, f: dict | None = None) -> bool:
    """Seed to Series A. Without a named round the sum of its raises in two years decides."""
    if p.get("stage"):
        name = p["stage"]["name"].lower().strip()
        if not re.search(r"convertible|\bsafe\b|\bnote|bridge|grant|unnamed|undisclosed", name):  # these say how money came, not how far a firm is
            return name in EARLY
    return not f or f["raised"] <= EARLY_USD


def since_then(p: dict, f: dict | None) -> dict | None:
    """Money told to the SEC long after the last round that a page names. The site must not show an old round as if nothing had happened."""
    if not p.get("stage") or not f:
        return None
    last = p["stage"]["date"] + "-28"[: 10 - len(p["stage"]["date"])] if len(p["stage"]["date"]) == 7 else p["stage"]["date"]
    later = [r for r in f["raises"] if len(last) == 10 and (date.fromisoformat(r["date"]) - date.fromisoformat(last)).days > 90]
    return {"date": later[0]["date"], "sold": sum(r["sold"] for r in later)} if later else None


def gone(p: dict) -> str:
    return next((e["kind"] for e in p["events"] if e["kind"] in GONE), "")


def spent(calls: list[dict], names: dict[str, str]) -> float:
    return sum(c["cost_usd"] for c in calls if names.get(c.get("task")) in TASKS and not c.get("purpose"))


def run(firms: list[dict], profiles, state: dict, chosen: dict, find, by_hand, model, second, used: float, budget, today: date, get=fetch_start, sleep=time.sleep, research_limit: int = RESEARCH_A_RUN, picked: dict[str, str] | None = None) -> dict:
    """`profiles` keeps every profile in the database. `state` holds who is followed since when. Returns what happened."""
    did = {"researched": [], "not_found": [], "looked": 0, "news": [], "left": [], "failed": [], "stopped": ""}
    known = {f["id"]: f for f in firms}
    followed, tried = state.setdefault("followed", {}), state.setdefault("tried", {})
    start = budget.spent() if budget else 0.0
    room = lambda: model is not None and used + (budget.spent() - start) < SHARE_USD and budget.spent() < budget.cap * STOP_AT

    def firm(name: str) -> dict:
        return find(firms, name) or by_hand(name)
    asked, no = {}, {firm(n)["id"] for n in chosen["stop"]}
    for n in chosen["follow"]:
        f = firm(n)
        asked[f["id"]] = f
        followed.setdefault(f["id"], {"since": today.isoformat(), "by": "owner"})["by"] = "owner"
    for i, since in (picked or {}).items():  # What the analysts brought is followed for good, so that one can see later if they were right.
        if i not in no and i in profiles:
            followed.setdefault(i, {"since": since, "by": "analyst"})
    for i in [i for i, x in followed.items() if i in no or x["by"] == "owner" and i not in asked]:
        del followed[i]
        did["left"].append(f"{i}: the owner's choice")

    def waits(i: str) -> bool:
        """An honest "not found" is asked again after weeks, a technical error after three days."""
        t = tried.get(i)
        return bool(t) and (today - date.fromisoformat(t["at"])).days < (3 if t.get("error") else RETRY_DAYS * (4 if t["found"] else 1))

    def study(f: dict) -> dict | None:
        old = profiles[f["id"]] if f["id"] in profiles else None
        try:
            p = research(f, model, second, today, get, sleep)
        except BudgetExceeded:
            raise
        except (ModelError, ValueError, TypeError, KeyError, AttributeError) as e:
            did["failed"].append(f"{f['name']}: {type(e).__name__} {str(e)[:100]}")
            tried[f["id"]] = {"at": today.isoformat(), "found": False, "error": True}
            return None
        tried[f["id"]] = {"at": today.isoformat(), "found": p["found"]}
        if not p["found"]:
            did["not_found"].append(f["name"])
            return None
        if old:  # What was seen before stays, also when a page is gone today.
            have = p["events"]
            p["events"] = old["events"]
            p["looked"] = old["looked"]
            merge(p, have, [], today)
        p["looked"] = today.isoformat()
        merge(p, from_forms(p | {"at": "2000-01-01"}, f), [], today)
        p = tidy(p)
        profiles[f["id"]] = p
        did["researched"].append(f["name"])
        return p
    try:
        # 1. Companies that the owner asked for come first.
        for i, f in asked.items():
            if i not in profiles and room() and not waits(i):
                study(f)
        # 2. What is new about the followed ones, the longest wait first.
        due = sorted((i for i in followed if i in profiles), key=lambda i: profiles[i]["looked"])
        for i in due:
            p = tidy(profiles[i])
            fresh, forms = [], from_forms(p, known.get(i))
            looked = p["looked"]
            if forms:
                fresh += merge(p, forms, [], today)
                p["looked"] = looked
            if (today - date.fromisoformat(looked)).days >= LOOK_DAYS and did["looked"] < LOOKS_A_RUN and room():
                try:
                    fresh += merge(p, *look(p, model, second, today, get, sleep), today)
                    did["looked"] += 1
                except (ModelError, ValueError, TypeError, KeyError, AttributeError) as e:
                    did["failed"].append(f"{p['name']}: {type(e).__name__} {str(e)[:100]}")
            did["news"] += [{"id": i, "name": p["name"]} | {k: e[k] for k in ("date", "kind", "title", "url")} for e in fresh]
            profiles[i] = p
            if followed[i]["by"] == "agent" and (gone(p) or not early(p, known.get(i)) or not known_enough(p)):
                del followed[i]
                did["left"].append(f"{p['name']}: {gone(p) or (p['stage'] or {}).get('name') or ('raised too much for an early round' if known_enough(p) else 'too little is known')}")
        # 3. Free places go to the best companies that nobody has looked at yet.
        n = 0
        for f in firms:
            if len(followed) >= SLOTS or n >= research_limit or not room():
                break
            i = f["id"]
            if i in followed or i in no or f["raised"] > EARLY_USD or waits(i):
                continue
            n += 1
            p = study(f)
            if p and p["same"] and known_enough(p) and early(p, f) and not gone(p):
                followed[i] = {"since": today.isoformat(), "by": "agent"}
        # 4. With all places taken, the oldest profile is written again.
        old = [i for i in due if i in followed and (today - date.fromisoformat(profiles[i]["at"])).days >= AGAIN_DAYS]
        for i in old[:2]:
            if room() and i in known:
                study(known[i])
        if not room() and model is not None:
            did["stopped"] = "The share of the month's budget for startups is used"
    except BudgetExceeded:
        did["stopped"] = "The month's budget is used"
    return did


def public(p: dict, f: dict | None, followed: dict | None, now: datetime | None = None) -> dict:
    """What the site shows. The copied words stay in the database, because they belong to the pages."""
    out = {k: v for k, v in p.items() if k not in ("quotes", "found", "check")} | {"check": {k: v for k, v in p["check"].items() if k != "lost"} | {"lost": len(p["check"]["lost"])}, "followed": followed, "after_stage": since_then(p, f)}
    if f:
        out |= {"record": {k: f[k] for k in ("legal", "city", "founded", "industry", "patents", "topics", "signs", "layers")} | {"state": area(f["state"]), "cik": f["cik"], "yc": f["yc"], "grants": f["grants"] and {k: f["grants"][k] for k in ("count", "usd", "last", "agency", "title")},
                            "raises": [{"date": r["date"], "sold": r["sold"], "url": form_url(f["cik"], r["id"])} for r in f["raises"]]}}
    return out
