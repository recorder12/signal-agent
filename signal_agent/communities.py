"""Reads what people write in small, expert communities, one full week at a time.

Every reader returns the same thing: who wrote (only to count different people), where, and the words.
Names of members are never stored or published. Any failure is a SourceError.
"""
from __future__ import annotations

import gzip
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from .web import SourceError, agent, fetch

FILE = Path(__file__).with_name("community_sources.json")
PAUSE = {"hacker-news": 0.4, "lobsters": 4, "discourse": 1.0, "stack-exchange": 0.5}
PAGES = 1500  # a reader that turns more pages for one week has lost its place


def sources() -> dict:
    return json.loads(FILE.read_text())


def _json(url: str, get) -> dict | list:
    raw = get(url)
    try:
        # Stack Exchange always sends packed answers.
        return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
    except (ValueError, OSError, EOFError) as e:
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc} sent something that is not JSON") from e


def plain(text: str | None) -> str:
    """Words only: no code, quotes of other people, links or tags."""
    text = re.sub(r"(?s)<pre>.*?</pre>|<code>.*?</code>|```.*?```|`[^`\n]*`|\[quote.*?\[/quote\]", " . ", text or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)</?p>|<br\s*/?>|<li>", " . ", text)))
    text = re.sub(r"(?m)^\s*>.*$", " ", text)
    text = re.sub(r"!?\[([^\]\n]*)\]\([^)\s]*\)", r"\1", text)
    return re.sub(r"\s+", " ", re.sub(r"https?://\S+", " . ", text)).strip()


def _time(text: str) -> datetime:
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _span(week: str) -> tuple[datetime, datetime]:
    a = datetime.combine(date.fromisoformat(week), datetime.min.time(), timezone.utc)
    return a, a + timedelta(days=7)


def hn_search(spans: list[tuple[int, int]], get, sleep, query: str = "") -> list[dict]:
    """Every story and comment in these spans of seconds. The search gives 1,000 rows at most, so a busy span is cut in two."""
    todo, out = list(spans), {}
    words = f"&query={urllib.parse.quote(query)}&typoTolerance=false" if query else ""
    while todo:
        x, y = todo.pop()
        sleep(PAUSE["hacker-news"])
        d = _json(f"https://hn.algolia.com/api/v1/search_by_date?tags=(story,comment)&hitsPerPage=1000&attributesToHighlight=none{words}"
                  f"&attributesToRetrieve=author,created_at_i,title,story_text,comment_text,story_id,story_title&numericFilters=created_at_i%3E%3D{x},created_at_i%3C{y}", get)
        try:
            if d["nbHits"] > 1000 and y - x > 60:
                todo += [(x, (x + y) // 2), ((x + y) // 2, y)]
                continue
            for h in d["hits"]:
                if "author" not in h:  # now and then the archive has a row without a writer
                    continue
                out[h["objectID"]] = {"who": h["author"], "at": h["created_at_i"], "thread": str(h.get("story_id") or h["objectID"]), "title": h.get("title") or "", "about": h.get("title") or h.get("story_title") or "",
                                      "text": plain(h.get("comment_text") or h.get("story_text")), "url": f"https://news.ycombinator.com/item?id={h['objectID']}"}
        except (KeyError, TypeError) as e:
            raise SourceError("Hacker News search had an unknown layout") from e
    return list(out.values())


def hacker_news(source: dict, week: str, start, get, sleep) -> tuple[list[dict], object]:
    x = int(_span(week)[0].timestamp())
    return hn_search([(x + i * 7200, x + (i + 1) * 7200) for i in range(84)], get, sleep), None


def lobsters(source: dict, week: str, start, get, sleep) -> tuple[list[dict], object]:
    a, b = _span(week)
    page, out = max(1, int(start or 1) - 1), []
    for _ in range(PAGES):
        sleep(PAUSE["lobsters"])
        for wait in (90, 180, 0):
            try:
                rows = _json(f"{source['url']}/newest/page/{page}.json", get)
                break
            except SourceError as e:
                # The site asked for a slower pace, so it gets one.
                if "HTTP 429" not in str(e) or not wait:
                    raise
                sleep(wait)
        try:
            times = [_time(r["created_at"]) for r in rows]
            for r, t in zip(rows, times):
                if a <= t < b:
                    who = r["submitter_user"]
                    out.append({"who": who if isinstance(who, str) else who["username"], "thread": r["short_id"], "title": r["title"],
                                "text": plain(r.get("description_plain") or r.get("description")), "url": r.get("comments_url") or f"{source['url']}/s/{r['short_id']}"})
        except (KeyError, TypeError, ValueError) as e:
            raise SourceError("Lobsters had an unknown layout") from e
        if not rows or max(times) < a:
            return list({r["thread"]: r for r in out}.values()), page
        page += 1
    raise SourceError("Lobsters did not reach the start of the week")


def discourse(source: dict, week: str, start, get, sleep) -> tuple[list[dict], object]:
    """Newest first. `start` is the page where this week begins, if it is known. Returns the same for the week before."""
    a, b = _span(week)
    before, out, border = start, {}, None
    for _ in range(PAGES):
        sleep(PAUSE["discourse"])
        rows = _json(f"{source['url']}/posts.json" + (f"?before={before}" if before else ""), get)
        try:
            rows = rows["latest_posts"]
            if not rows:
                # A page covers 50 numbers. Hidden and deleted posts leave gaps, so it can be empty before the end.
                if before and before > 50:
                    before -= 50
                    continue
                return list(out.values()), border or before
            times = [_time(r["created_at"]) for r in rows]
            for r, t in zip(rows, times):
                if a <= t < b:
                    out[r["id"]] = {"who": r["username"], "thread": str(r["topic_id"]), "title": r.get("topic_title") or "", "text": plain(r.get("raw") or r.get("cooked")),
                                    "url": f"{source['url']}/t/{r['topic_id']}/{r.get('post_number', 1)}"}
            top, low = max(r["id"] for r in rows), min(r["id"] for r in rows)
            # The page with the first older post also belongs to the week before.
            if border is None and min(times) < a:
                border = before or top
            if max(times) < a:
                return list(out.values()), border
        except (KeyError, TypeError, ValueError) as e:
            raise SourceError(f"{source['name']} had an unknown layout") from e
        if before and top > before:
            raise SourceError(f"{source['name']} repeats the same page")
        before = low - 1
        if before < 1:  # the forum is younger than this week
            return list(out.values()), border or 1
    raise SourceError(f"{source['name']} did not reach the start of the week")


def stack_exchange(source: dict, week: str, start, get, sleep) -> tuple[list[dict], object]:
    a, b = _span(week)
    out = []
    for page in range(1, 40):
        sleep(PAUSE["stack-exchange"])
        d = _json(f"https://api.stackexchange.com/2.3/questions?site={source['id']}&pagesize=100&page={page}&order=desc&sort=creation"
                  f"&fromdate={int(a.timestamp())}&todate={int(b.timestamp()) - 1}", get)
        try:
            for q in d["items"]:
                out.append({"who": str((q.get("owner") or {}).get("user_id") or q["question_id"]), "thread": str(q["question_id"]), "title": html.unescape(q["title"]),
                            "text": " . ".join(t.replace("-", " ") for t in q["tags"]), "url": q["link"]})
        except (KeyError, TypeError) as e:
            raise SourceError("Stack Exchange had an unknown layout") from e
        if d.get("quota_remaining", 99) < 5:
            raise SourceError("Stack Exchange allows no more requests today")
        if d.get("backoff"):
            sleep(d["backoff"])
        if not d.get("has_more"):
            return out, None
    raise SourceError("Stack Exchange had too many pages for one week")


READERS = {"hacker-news": hacker_news, "lobsters": lobsters, "discourse": discourse, "stack-exchange": stack_exchange}


def read_week(source: dict, week: str, start=None, get=fetch, sleep=time.sleep) -> tuple[list[dict], object]:
    return READERS[source["kind"]](source, week, start, get, sleep)


# ---- experts -------------------------------------------------------------

def feed(raw: bytes) -> list[dict]:
    """The entries of an RSS or Atom feed."""
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise SourceError("The feed is not valid XML") from e
    name = lambda e: e.tag.rsplit("}", 1)[-1].lower()
    out = []
    for e in root.iter():
        if name(e) not in ("item", "entry"):
            continue
        parts: dict[str, str] = {}
        for c in e:
            value = "".join(c.itertext())
            if name(c) == "link" and c.get("href"):
                if c.get("rel", "alternate") != "alternate":
                    continue
                value = c.get("href")
            if len(value) > len(parts.get(name(c), "")):
                parts[name(c)] = value.strip()
        when = parts.get("pubdate") or parts.get("published") or parts.get("date") or parts.get("updated")
        try:
            t = parsedate_to_datetime(when) if when and "," in when else _time(when)
        except (TypeError, ValueError):
            continue
        t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        out.append({"at": t.astimezone(timezone.utc).date().isoformat(), "title": plain(parts.get("title")), "url": parts.get("link", ""),
                    "text": plain(max((parts.get(k, "") for k in ("encoded", "content", "description", "summary")), key=len))})
    if not out:
        raise SourceError("The feed has no dated entries")
    return out


# ---- the public, and people who build ------------------------------------

def article(name: str, get=fetch) -> tuple[str, str] | None:
    """(title, short description) of the English Wikipedia page whose title, or the title it leads to, is this name."""
    d = _json("https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=pageprops&titles=" + urllib.parse.quote(name), get)
    try:
        page = next(iter(d["query"]["pages"].values()))
    except (KeyError, TypeError, StopIteration, AttributeError) as e:
        raise SourceError("Wikipedia had an unknown layout") from e
    # A list of meanings is not a page about the topic.
    return None if "missing" in page or "invalid" in page or "disambiguation" in (page.get("pageprops") or {}) else (page["title"], str((page.get("pageprops") or {}).get("wikibase-shortdesc", "")))


def views(title: str, weeks: list[str], get=fetch) -> list[int]:
    """Readers of the page in each week, oldest first. Robots are left out by Wikipedia."""
    a, b = date.fromisoformat(weeks[0]), date.fromisoformat(weeks[-1]) + timedelta(days=6)
    try:
        d = _json("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
                  f"{urllib.parse.quote(title.replace(' ', '_'), safe='')}/daily/{a:%Y%m%d}00/{b:%Y%m%d}00", get)
        out = dict.fromkeys(weeks, 0)
        for i in d["items"]:
            day = datetime.strptime(i["timestamp"][:8], "%Y%m%d").date()
            week = (day - timedelta(days=day.weekday())).isoformat()
            if week in out:
                out[week] += i["views"]
    except (KeyError, TypeError, ValueError) as e:
        raise SourceError("Wikipedia views had an unknown layout") from e
    return [out[w] for w in weeks]


def github(url: str, sleep=time.sleep) -> bytes:
    """With the token of the run, GitHub allows 30 searches a minute instead of 10. When it says stop, we wait as long as it asks."""
    token = os.environ.get("GITHUB_TOKEN", "")
    request = urllib.request.Request(url, headers={"User-Agent": agent(), "Accept": "application/vnd.github+json"} | ({"Authorization": f"Bearer {token}"} if token else {}))
    try:
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429):
                raise
            sleep(min(300, int(e.headers.get("Retry-After") or 65)))
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"api.github.com: {e}") from e


def new_projects(phrase: str, start: date, end: date, get=github) -> int:
    """Public GitHub projects started in these days that name the phrase in their title or description. Stars are not used: they can be bought."""
    q = urllib.parse.quote(f'"{phrase}" in:name,description created:{start}..{end}')
    d = _json(f"https://api.github.com/search/repositories?per_page=1&q={q}", get)
    if not isinstance(d.get("total_count"), int):
        raise SourceError("GitHub search had an unknown layout")
    return d["total_count"]
