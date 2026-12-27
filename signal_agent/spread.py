"""Layer 2: how a topic spreads through small communities, and whether now is early.

Code counts different people, never posts, so one loud person is one person. The score asks where a topic
is going, not how big it is. The best moment is a slow, steady rise in several communities that the public has not noticed.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
from math import log2
from statistics import median

from . import communities as c
from . import layer_1, phrases, trends
from .budget import BudgetExceeded
from .crosscheck import load_prompt
from .models import ModelError
from .web import SourceError

HISTORY = 52       # weeks kept for each community
LINE = 26          # weeks of scores shown
MINUTES = 150      # then it saves and stops. The next run goes on.
KEEP = {"hacker-news": 3}  # people a week. Smaller communities keep every phrase.
LEAST = {"hacker-news": 12}  # people in four weeks before a rise is listed
SMALL_LEAST = 4
LISTED, FOLLOWED = 15, 60
RISE = 1.5         # four weeks against the twelve before
EXPERT_WEEKS = 8
# A page this busy, or this much busier than before, means the public already knows.
HOT_VIEWS, HOT_GROWTH = 50_000, 3.0


# ---- counting ------------------------------------------------------------

def count(items: list[dict], keep: int = 1) -> dict:
    """Different people, and different discussions, for each phrase."""
    found, names = [], set()
    for i in items:
        maybe: set[str] = set()
        words = phrases.extract(i["title"], i["text"], maybe=maybe)
        names |= {f for f in words if f.count(" ") == 3}
        found.append((i["who"], i["thread"], words, maybe))
    found = [(who, thread, words | (maybe & names)) for who, thread, words, maybe in found]

    def different(part: int, wanted=None) -> Counter:
        out: Counter = Counter()
        rows = sorted(found, key=lambda r: r[part])
        for _, group in groupby(rows, key=lambda r: r[part]):
            words = set().union(*(r[2] for r in group))
            out.update(words if wanted is None else words & wanted)
        return out
    people = {f: n for f, n in different(0).items() if n >= keep}
    threads = different(1, people.keys())
    return {"people": len({r[0] for r in found}), "posts": len(items), "counts": {f: [n, threads[f]] for f, n in people.items()}}


def last_week(today: date) -> date:
    """A week is read when it is over."""
    return trends.monday(today) - timedelta(weeks=1)


def collect(today: date, listing: list[dict], weeks, meta, read=c.read_week, clock=time.time) -> dict[str, dict]:
    """Newest week first, so the site is useful long before a year is loaded. A failed source does not stop the others."""
    began, out = clock(), {}
    end = last_week(today)
    wanted = trends.weeks_back(end, 0, HISTORY)
    # Weeks counted under different rules must never be compared, so a new rule reads the year again.
    if ("rules" in meta and meta["rules"]) != phrases.rules():
        for s in listing:
            meta[f"weeks:{s['id']}"] = []
        meta["rules"] = phrases.rules()
    # Hacker News is by far the largest, so it comes last and cannot use up the time of the others.
    for s in sorted(listing, key=lambda s: s["kind"] == "hacker-news"):
        starts = meta[f"starts:{s['id']}"] if f"starts:{s['id']}" in meta else {}
        have = set(meta[f"weeks:{s['id']}"] if f"weeks:{s['id']}" in meta else [])
        state = {"status": "ok"}
        for i, week in enumerate(wanted):
            if week in have:
                continue
            if clock() - began > MINUTES * 60:
                state["note"] = "Older weeks are still being read."
                break
            try:
                items, stop = read(s, week, starts.get(wanted[i - 1]) if i else None)
                # A page before the next week is where the week after it begins.
            except SourceError as e:
                state = {"status": "source_error", "message": str(e)[:200]}
                break
            if not items and s["kind"] == "hacker-news":
                state = {"status": "source_error", "message": "Hacker News returned an empty week"}
                break
            made = weeks[f"{s['id']}:{week}"] = count(items, KEEP.get(s["kind"], 1))
            if i == 0:
                meta[f"examples:{s['id']}"] = {"week": week, "links": example_links(items, set(made["counts"]))}
            starts[week] = stop
            have.add(week)
            meta[f"starts:{s['id']}"] = {w: v for w, v in starts.items() if w in wanted}
            meta[f"weeks:{s['id']}"] = sorted(w for w in have if w in wanted)
            print(f"{s['name']} {week}: {len(items)} posts", flush=True)
        # Only an unbroken row of weeks can be compared.
        row = 0
        while row < len(wanted) and wanted[row] in have:
            row += 1
        out[s["id"]] = state | {"weeks": row}
    return out


def example_links(items: list[dict], wanted: set[str], limit: int = 30_000) -> dict[str, list[str]]:
    """One discussion for each phrase: the first with the phrase in its title, or else in its text."""
    out: dict[str, list[str]] = {}
    for strong in (True, False):
        for i in items:
            for f in phrases.extract(i["title"], "" if strong else i["text"]) & wanted:
                if f not in out and len(out) < limit:
                    out[f] = [i["title"][:140], i["url"]]
    return out


class Table:
    """People and shares for any phrase in any community, oldest week first."""

    def __init__(self, listing: list[dict], states: dict[str, dict], weeks, end: date, least: int = 20):
        self.ids = [s["id"] for s in listing if states[s["id"]]["weeks"] >= least]
        self.kind = {s["id"]: s["kind"] for s in listing}
        self.length = min((states[i]["weeks"] for i in self.ids), default=0)
        self.weeks = trends.weeks_back(end, 0, self.length)[::-1]
        self.data = {i: [weeks[f"{i}:{w}"] for w in self.weeks] for i in self.ids}

    def people(self, source: str, phrase: str) -> list[int]:
        return [w["counts"].get(phrase, (0, 0))[0] for w in self.data[source]]

    def threads(self, source: str, phrase: str) -> list[int]:
        return [w["counts"].get(phrase, (0, 0))[1] for w in self.data[source]]

    def share(self, source: str, phrase: str) -> list[float]:
        """Of 1,000 active people, so a busy week does not look like a trend."""
        return [n / w["people"] * 1000 if w["people"] else 0.0 for n, w in zip(self.people(source, phrase), self.data[source])]


def smooth(values: list[float], n: int = 4) -> list[float]:
    return [sum(values[max(0, i - n + 1):i + 1]) / (i - max(0, i - n + 1) + 1) for i in range(len(values))]


def streak(values: list[float]) -> int:
    """How many weeks in a row the value went up, counted back from the last."""
    n = 0
    while n + 1 < len(values) and values[-1 - n] > values[-2 - n] * 1.0001:
        n += 1
    return n


def growth(values: list[float]) -> float | None:
    """The last four weeks against the twelve before. None: nothing before."""
    now, before = sum(values[-4:]) / 4, sum(values[-16:-4]) / 12
    return now / before if before else None


def rising_in(people: list[int], share: list[float], least: int) -> bool:
    g = growth(share)
    return len(share) >= 16 and sum(people[-4:]) >= least and (g is None or g >= RISE)


def by_community(t: Table) -> dict[str, list[dict]]:
    """Everything that rises in one community, signal or not."""
    out = {}
    for s in t.ids:
        least, last = LEAST.get(t.kind[s], SMALL_LEAST), t.data[s][-4:]
        rows = []
        for phrase in {p for w in last for p in w["counts"]}:
            people = t.people(s, phrase)
            if sum(people[-4:]) < least:
                continue
            share = t.share(s, phrase)
            if not rising_in(people, share, least):
                continue
            g, now, before = growth(share), sum(people[-4:]), sum(people[-16:-4]) / 3
            rows.append({"phrase": phrase, "now": now, "before": round(before, 1), "change": trends.pct(g, 1) if g else None, "streak": streak(smooth(share)),
                         "threads": sum(t.threads(s, phrase)[-4:]), "score": log2((now + 3) / (before + 3)), "weekly": [round(v, 2) for v in smooth(share)[-LINE:]]})
        rows.sort(key=lambda r: -r["score"])
        out[s] = trends.distinct(rows, 60)
    return out


# ---- the score -----------------------------------------------------------

def score(shares: dict[str, list[float]], people: dict[str, list[int]], least: dict[str, int], experts: int = 0, public: list[float] | None = None) -> dict:
    """0 to 100, from numbers up to the last week given. It rises when more communities join, week after week, without a jump."""
    joined = [s for s in shares if rising_in(people[s], shares[s], least[s])]
    # Each community counts against its own usual level, or the largest would decide alone.
    n = min(map(len, shares.values()))
    total = [0.0] * n
    for s, values in shares.items():
        usual = max(sum(values) / len(values), 1e-9)
        total = [a + b / usual for a, b in zip(total, values)] if sum(values) else total
    line = smooth(total)
    weeks = streak(line)
    steps = [max(0.0, b - a) for a, b in zip(line[-9:], line[-8:])]
    even = 1 - max(steps) / sum(steps) if sum(steps) else 0.0
    # Two weeks well under the best two of the last month: a wave that is already going down.
    pairs = [a + b for a, b in zip(total[-5:-1], total[-4:])]
    falling = bool(pairs) and pairs[-1] < 0.6 * max(pairs)
    interest = growth(public) if public and len(public) >= 16 else None
    hot = bool(public) and (sum(public[-4:]) / 4 >= HOT_VIEWS or (interest or 0) >= HOT_GROWTH)
    parts = {"communities": (0, 10, 22, 30)[min(len(joined), 3)], "streak": round(min(weeks, 8) / 8 * 25), "steady": round(min(1.0, even / 0.75) * 20) if joined else 0,
             "experts": (0, 5, 10, 15)[min(experts, 3)], "public": 10 if interest and interest >= 1.1 and not hot else 0}
    if not joined:
        parts |= {"streak": 0, "public": 0}
    return {"score": sum(parts.values()), "parts": parts, "joined": joined, "streak": weeks, "public_growth": interest, "hot": hot, "falling": falling}


def stage(history: list[int], now: dict) -> str:
    """History is the score of each week, oldest first."""
    last, up = history[-1], 0
    while up + 1 < len(history) and history[-1 - up] >= history[-2 - up] and up < 12:
        up += 1
    if now["hot"]:
        return "hot"
    if max(history[-12:]) >= 45 and last <= max(history[-12:]) * 0.6:
        return "fading"
    if not now["falling"] and last >= 30 and up >= 3 and last - history[-1 - up] >= 10:
        return "early"
    return "spreading" if last >= 60 else "watch" if last >= 30 else "quiet"


def steady(people: list[int]) -> bool:
    """The last eight weeks, without one loud week: none holds more than a fifth of the people, and a normal week has three or more."""
    eight = people[-8:]
    return len(eight) == 8 and max(eight) <= 0.2 * sum(eight) and median(eight) >= 3


def gates(t: Table, phrase: str, now: dict, builders: dict | None) -> dict[str, bool | None]:
    """The four tests a topic must pass before it is called a signal. None: could not be tested."""
    people = {s: t.people(s, phrase) for s in t.ids}
    threads = {s: t.threads(s, phrase) for s in t.ids}
    appeared = any(sum(people[s][-4:]) >= 10 and sum(threads[s][-4:]) >= 5 and rising_in(people[s], t.share(s, phrase), 10) for s in t.ids)
    all_people = [sum(people[s][i] for s in t.ids) for i in range(t.length)]
    built = None if builders is None else builders["now"] >= 10 and builders["now"] >= 1.3 * builders["before"]
    return {"appeared": appeared, "lasted": steady(all_people), "crossed": len(now["joined"]) >= 2, "built": built}


def first_steady(weekly: list[int]) -> int | None:
    """The week, counted from 1, in which a topic of the past would have passed. The live rules need 16 weeks, so this does too."""
    return next((i for i in range(16, len(weekly) + 1) if steady(weekly[:i]) and sum(weekly[i - 4:i]) >= 10), None)


def is_new(t: Table, phrase: str) -> bool:
    """At least three times as common as in the older part of the year. "SQLite" and "signal" are always there, so a good month is not a beginning."""
    share = [sum(t.people(s, phrase)[i] for s in t.ids) / max(1, sum(t.data[s][i]["people"] for s in t.ids)) for i in range(t.length)]
    old = share[:-16] or share[:1]
    return sum(share[-4:]) / 4 >= 3 * sum(old) / len(old)


def look_twice(items: list[dict], model, cache) -> tuple[dict[int, dict], str]:
    """A model says which names are too vague, which Wikipedia pages are about something else, and which topics are one story.

    Without an answer nothing is joined and no page is trusted.
    """
    prompt, content = load_prompt("topics"), json.dumps([{"n": i, **x} for i, x in enumerate(items)], ensure_ascii=False)
    key = "topics:" + hashlib.sha256((prompt + content).encode()).hexdigest()[:24]
    blank = {i: {"specific": True, "same_page": False, "part_of": None} for i in range(len(items))}
    try:
        if key not in cache:
            if model is None:
                raise ModelError("no model is configured")
            cache[key] = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", model.ask(prompt, f"<topics>\n{content}\n</topics>", 8192).text.strip()))["rows"]
        for r in cache[key]:
            if r.get("n") in blank:
                other = r.get("part_of")
                blank[r["n"]] = {"specific": r.get("specific") is True, "same_page": r.get("same_page") is True, "part_of": other if other in blank and other != r["n"] else None}
        return blank, ""
    except (ModelError, BudgetExceeded, ValueError, KeyError, TypeError, AttributeError) as e:
        return blank, f"Topics were not read a second time ({type(e).__name__}), so Wikipedia is left out."


# ---- experts -------------------------------------------------------------

def read_experts(listing: list[dict], meta, today: date, get=c.fetch) -> tuple[dict[str, dict], dict[str, list[dict]]]:
    """({expert: status}, {expert: posts}). Feeds show only the latest posts, so phrases are kept here and the record grows."""
    state, kept = {}, meta["experts"] if "experts" in meta else {}
    since = (today - timedelta(weeks=HISTORY)).isoformat()
    for e in listing:
        old = {p["url"]: p for p in kept.get(e["name"], [])}
        try:
            for p in c.feed(get(e["feed"])):
                if p["at"] >= since and p["url"] not in old:
                    old[p["url"]] = {"at": p["at"], "title": p["title"][:160], "url": p["url"], "phrases": sorted(phrases.extract(p["title"], p["text"]))}
            state[e["name"]] = {"status": "ok"}
        except SourceError as err:
            state[e["name"]] = {"status": "source_error", "message": str(err)[:160]}
        kept[e["name"]] = sorted((p for p in old.values() if p["at"] >= since), key=lambda p: p["at"], reverse=True)[:80]
    meta["experts"] = {k: v for k, v in kept.items() if k in {e["name"] for e in listing}}
    return state, meta["experts"]


def mentions(posts: dict[str, list[dict]], wanted: set[str]) -> dict[str, list[dict]]:
    """{phrase: [{expert, at, title, url}]}, newest first, one row an expert: the first time and the latest."""
    out: dict[str, list[dict]] = {}
    for name, rows in posts.items():
        for phrase in wanted:
            found = [p for p in rows if phrase in p["phrases"]]
            if found:
                out.setdefault(phrase, []).append({"expert": name, "at": found[0]["at"], "first": found[-1]["at"], "times": len(found), "title": found[0]["title"], "url": found[0]["url"]})
    return {k: sorted(v, key=lambda m: m["at"], reverse=True) for k, v in out.items()}


def one_story(topics: list[dict]) -> list[dict]:
    """Of the names of one story the highest score is shown, and the others are listed under it."""
    parent = {r["n"]: r["story"] for r in topics}

    def root(n: int) -> int:
        seen = {n}
        while parent.get(n) is not None and parent[n] in parent and parent[n] not in seen:
            n = parent[n]
            seen.add(n)
        return min(seen) if parent.get(n) in seen else n
    out: dict[int, dict] = {}
    for r in sorted(topics, key=lambda r: (-r["score"], -r["people"])):
        key = root(r["n"])
        if key in out:
            out[key]["also"].append(r["name"])
        else:
            out[key] = {k: v for k, v in r.items() if k not in ("n", "story")} | {"also": []}
    return list(out.values())


# ---- the run -------------------------------------------------------------

def follow(rows: dict[str, list[dict]], previous: list[str], posts: dict[str, list[dict]], end: date) -> list[str]:
    """Phrases worth a full history: rising somewhere, best first those that rise in several places, and all that were early before."""
    where = Counter(r["phrase"] for found in rows.values() for r in found)
    best = {}
    for found in rows.values():
        for r in found:
            best[r["phrase"]] = max(best.get(r["phrase"], 0), r["score"] + min(r["streak"], 8) / 8)
    since = (end - timedelta(weeks=EXPERT_WEEKS)).isoformat()
    said = Counter(f for rows_ in posts.values() for f in {f for p in rows_ if p["at"] >= since for f in p["phrases"]} if f in best)
    order = sorted(best, key=lambda p: (-where[p], -min(said[p], 3), -best[p], p))
    return list(dict.fromkeys(previous + order))


def run(previous: dict | None, *, weeks, meta, listing: dict | None = None, model=None, cache=None, now: datetime | None = None, read=c.read_week,
        get=c.fetch, find=c.article, views=c.views, projects=c.new_projects, sleep=time.sleep) -> dict:
    now, previous, listing = now or datetime.now(timezone.utc), previous or {}, listing or c.sources()
    today, at, cache = now.date(), now.isoformat(timespec="seconds"), {} if cache is None else cache
    end = last_week(today)
    states = collect(today, listing["communities"], weeks, meta, read)
    for s in listing["communities"]:
        ok = states[s["id"]]["status"] == "ok"
        states[s["id"]] |= {"checked_at": at if ok else previous.get("sources", {}).get(s["id"], {}).get("checked_at")}
    experts, posts = read_experts(listing["experts"], meta, today, get)
    out = {"run_at": at, "sources": states, "communities": [{k: s[k] for k in ("id", "name", "about", "url")} for s in listing["communities"]],
           "experts": [{"name": e["name"], "field": e["field"], "url": "/".join(e["feed"].split("/")[:3])} | experts[e["name"]] for e in listing["experts"]]}
    t = Table(listing["communities"], states, weeks, end)
    keep = {k: previous[k] for k in ("through", "weeks", "rising", "topics", "note") if k in previous}
    # Without one of the communities every topic in it would seem to fall. Two weeks later the others go on alone.
    recent = lambda s: (states[s].get("checked_at") or "") >= (now - timedelta(days=14)).isoformat()
    lost = [s for s in previous.get("compared", []) if s in states and s not in t.ids and states[s]["status"] != "ok" and recent(s)]
    if not t.ids or lost:
        return out | keep | {"loading": not previous.get("topics"), "compared": previous.get("compared", [])}

    found = by_community(t)
    links = {s: meta[f"examples:{s}"]["links"] if f"examples:{s}" in meta else {} for s in t.ids}
    chosen = follow(found, [r["phrase"] for r in previous.get("topics", []) if r["stage"] in ("early", "spreading")], posts, end)[:FOLLOWED * 3]
    example = {}
    for s in t.ids:
        for r in found[s]:
            example.setdefault(r["phrase"], links[s].get(r["phrase"], ["", ""])[0])
    names, note = layer_1.label(set(chosen) | {r["phrase"] for rows in found.values() for r in rows}, {p: [{"title": x, "text": ""}] for p, x in example.items()}, model, cache, "community_words")
    rising = {}
    for s, rows in found.items():
        merged = layer_1.merge(rows, names, LISTED)
        for r in merged:
            link = links[s].get(r["phrase"])
            r["example"] = {"title": link[0] or "Open the discussion", "url": link[1]} if link else None
        rising[s] = sorted(merged, key=lambda r: (-r["streak"], -r["score"]))

    good = {}
    for p in chosen:
        n = names.get(p)
        if n and n["keep"] and is_new(t, p):
            good.setdefault(layer_1.plain_form(re.sub(r"\s*\([^()]*\)\s*$", "", n["name"])), (p, n))
    topics, said = [], mentions(posts, {p for p, _ in good.values()})
    least = {s: LEAST.get(t.kind[s], SMALL_LEAST) for s in t.ids}
    picked, pages, trouble = list(good.values())[:FOLLOWED], {}, {}
    for p, n in picked:
        try:
            sleep(0.2)
            pages[p] = find(re.sub(r"\s*\([^()]*\)\s*$", "", n["name"]))
        except SourceError as e:
            pages[p], trouble[p] = None, str(e)[:120]
    where = {c_["id"]: c_["name"] for c_ in listing["communities"]}
    second, doubt = look_twice([{"name": n["name"], "what": n["plain"], "example": example.get(p, ""), "communities": [where[s] for s in t.ids if any(r["phrase"] == p for r in found[s])],
                                 "wikipedia": pages[p] and f"{pages[p][0]}: {pages[p][1]}"} for p, n in picked], model, cache) if picked else ({}, "")
    note = " ".join(x for x in (note, doubt) if x)
    for place, (p, n) in enumerate(picked):
        if not second[place]["specific"]:
            continue
        shares, people = {s: t.share(s, p) for s in t.ids}, {s: t.people(s, p) for s in t.ids}
        page, seen = pages[p][0] if pages[p] and second[place]["same_page"] else None, None
        try:
            sleep(0.2)
            seen = views(page, t.weeks) if page else None
        except SourceError as e:
            trouble[p] = str(e)[:120]
        rows, history, first = said.get(p, []), [], {}
        for i in range(max(16, t.length - LINE), t.length + 1):
            day = (date.fromisoformat(t.weeks[i - 1]) + timedelta(days=6)).isoformat()
            since = (date.fromisoformat(day) - timedelta(weeks=EXPERT_WEEKS)).isoformat()
            heard = sum(any(since < x <= day for x in (m["first"], m["at"])) for m in rows)
            s_now = score({k: v[:i] for k, v in shares.items()}, {k: v[:i] for k, v in people.items()}, least, heard, seen[:i] if seen else None)
            history.append(s_now["score"])
            for k in s_now["joined"]:
                first.setdefault(k, t.weeks[i - 1])
        topics.append({"phrase": p, "name": n["name"], "kind": n["kind"], "plain": n["plain"], **s_now, "history": history, "stage": stage(history, s_now),
                       "path": sorted(({"community": k, "since": w, "now": k in s_now["joined"], "people": sum(people[k][-4:]), "streak": streak(smooth(shares[k]))} for k, w in first.items()), key=lambda x: x["since"]),
                       "experts": rows[:6], "expert_count": len(rows), "wikipedia": page, "views": seen[-LINE:] if seen else None, "public_checked": p not in trouble and not doubt, "story": second[place]["part_of"], "n": place, "people": sum(sum(v[-4:]) for v in people.values())})
    topics = one_story(topics)
    for r in topics:
        builders, r["gates"] = None, gates(t, r["phrase"], r, None)
        # GitHub allows few searches, so it is asked only about topics that passed the other three tests.
        if all(v for k, v in r["gates"].items() if k != "built"):
            try:
                sleep(5)
                day = end + timedelta(days=6)
                builders = {"now": projects(r["phrase"], day - timedelta(days=27), day), "before": projects(r["phrase"], day - timedelta(days=55), day - timedelta(days=28))}
            except SourceError as e:
                print(f"GitHub could not be asked about {r['name']}: {str(e)[:100]}", flush=True)
        r["builders"] = builders
        r["gates"] = gates(t, r["phrase"], r, builders)
        r["signal"] = all(r["gates"].values())
        # Several communities, an expert, and a public that only begins to look.
        r["jackpot"] = r["stage"] == "early" and r["gates"]["crossed"] and r["gates"]["lasted"] and r["parts"]["experts"] > 0 and r["parts"]["public"] > 0
    return out | {"through": (end + timedelta(days=6)).isoformat(), "weeks": t.weeks[-LINE:], "compared_weeks": t.length, "compared": t.ids, "rising": rising, "topics": topics, "note": note, "loading": False}
