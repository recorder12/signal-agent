"""arXiv: counts, recent papers and phrases that are rising. No model involved."""
from __future__ import annotations

import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, timedelta

from .web import SourceError, fetch

URL = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "o": "http://a9.com/-/spec/opensearch/1.1/"}
PAUSE = 3.1  # arXiv asks for three seconds between calls
PAGE = 1000
CATEGORIES = ["cs.CV", "cs.AR", "cs.DC", "cs.ET", "cs.RO", "cs.LG", "cs.AI", "eess.IV", "eess.SP",
              "physics.optics", "physics.app-ph", "physics.ins-det", "cond-mat.mtrl-sci", "cond-mat.mes-hall"]

# Function words and stock phrases of abstracts. They cannot start or end a phrase.
STOP = set("""a an and any are as at be been both but by can could do does each for from has have how however if in
into is it its may more most much new no not of on one only or our out over paper propose proposed show shows
such than that the their them then there these they this those through to two under up us use used using via was we were
what when where which while will with without within yet also across between among all based been during further high
low large small many different existing recent novel approach method methods results result work study present
introduce demonstrate achieve achieves improve improves significantly state-of-the-art experiments extensive
respectively compared code available same uses""".split())


def window(end: date, days: int) -> tuple[date, date]:
    """`days` full days, the last one being `end`."""
    return end - timedelta(days=days - 1), end


def dates(start: date, end: date) -> str:
    return f"submittedDate:[{start:%Y%m%d}0000 TO {end:%Y%m%d}2359]"


def phrases(terms: list[str]) -> str:
    return "(" + " OR ".join(f'ti:"{t}" OR abs:"{t}"' for t in terms) + ")"


def query(search: str, start: int = 0, size: int = 1, get=fetch, sleep=time.sleep) -> tuple[int, list[dict]]:
    url = f"{URL}?" + urllib.parse.urlencode({
        "search_query": search, "start": start, "max_results": size,
        "sortBy": "submittedDate", "sortOrder": "descending"})
    for attempt in range(4):
        sleep(PAUSE if attempt == 0 else 15 * 2 ** attempt)
        try:
            total, papers = parse(get(url))
        except SourceError:
            if attempt == 3:
                raise
            continue
        # arXiv sometimes answers with an empty page although results exist.
        if papers or total <= start:
            return total, papers
    raise SourceError("arXiv returned an empty page for a query with results")


def parse(xml: bytes) -> tuple[int, list[dict]]:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise SourceError(f"arXiv reply was not valid XML: {e}") from e
    total = root.findtext("o:totalResults", None, NS)
    if total is None:
        raise SourceError("arXiv reply had no total")
    papers = []
    for e in root.findall("a:entry", NS):
        link = e.findtext("a:id", "", NS)
        if "/api/errors" in link:
            raise SourceError("arXiv rejected the query: " + e.findtext("a:summary", "", NS)[:120])
        clean = lambda tag: re.sub(r"\s+", " ", e.findtext(tag, "", NS)).strip()
        papers.append({"title": clean("a:title"), "text": clean("a:summary"),
                       "url": link.replace("http://", "https://"), "date": clean("a:published")[:10]})
    return int(total), papers


def count(terms: list[str] | None, span: tuple[date, date], ask=query) -> int:
    search = dates(*span) if terms is None else f"{phrases(terms)} AND {dates(*span)}"
    return ask(search)[0]


def all_papers(span: tuple[date, date], ask=query) -> list[dict]:
    search = "(" + " OR ".join(f"cat:{c}" for c in CATEGORIES) + f") AND {dates(*span)}"
    out: dict[str, dict] = {}
    start, total = 0, 1
    while start < total:
        total, page = ask(search, start, PAGE)
        if not page:
            break
        out.update({p["url"]: p for p in page})
        start += len(page)
    if total and len(out) < total * 0.95:
        raise SourceError(f"arXiv returned {len(out)} of {total} papers")
    return list(out.values())


def paper_phrases(paper: dict) -> set[str]:
    found = set()
    text = re.sub(r"\S*(?:https?:|www\.|\.com|\.io)\S*", " . ", f"{paper['title']}. {paper['text']}".lower())
    for sentence in re.split(r"[.;:,()\[\]?!]\s|[.;:,()\[\]?!]$", text):
        words = re.findall(r"[a-z][a-z0-9\-]*[a-z0-9]|\d+[a-z]+", sentence)
        for n in (2, 3):
            for i in range(len(words) - n + 1):
                w = words[i:i + n]
                if w[0] not in STOP and w[-1] not in STOP:
                    found.add(" ".join(w))
    return found


def phrase_counts(papers: list[dict], minimum: int = 3) -> dict:
    counts = Counter(p for paper in papers for p in paper_phrases(paper))
    return {"papers": len(papers), "minimum": minimum,
            "counts": {k: v for k, v in counts.items() if v >= minimum}}


def rising(now: dict, base: list[dict], known: list[str], papers: list[dict], top: int = 10) -> list[dict]:
    """Phrases in at least 12 papers this week and four times their usual share."""
    base_papers = sum(b["papers"] for b in base)
    if not base_papers or not now["papers"]:
        return []
    scale, rows = now["papers"] / base_papers, []
    for phrase, n in now["counts"].items():
        if n < 12 or any(k.lower() in phrase or phrase in k.lower() for k in known):
            continue
        # A phrase below the stored minimum is counted at that minimum, not at zero.
        before = sum(b["counts"].get(phrase, b["minimum"] - 1) for b in base)
        expected = before * scale
        if n >= 4 * expected:
            rows.append((n / expected, n, expected, phrase))
    rows.sort(key=lambda r: (r[1] - r[2]) / r[2] ** 0.5, reverse=True)
    out: list[dict] = []
    for ratio, n, expected, phrase in rows:
        # "a b" and "a b c" are usually one idea.
        if any(phrase in o["phrase"] or o["phrase"] in phrase or len(set(phrase.split()) & set(o["phrase"].split())) > 1
               for o in out):
            continue
        example = next((p for p in papers if phrase in f"{p['title']} {p['text']}".lower()), None)
        if example is None:
            continue
        out.append({"phrase": phrase, "papers": n, "usual": round(expected, 1),
                    "example": {"title": example["title"], "url": example["url"]}})
        if len(out) == top:
            break
    return out
