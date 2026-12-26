"""SEC filings through EDGAR full-text search. No model involved."""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from datetime import date

from .web import SourceError, contact, fetch

URL = "https://efts.sec.gov/LATEST/search-index"
FORMS = "10-K,10-Q,8-K,S-1"
PAUSE = 0.3  # SEC allows ten requests a second


def search(phrase: str, span: tuple[date, date], get=fetch, sleep=time.sleep) -> tuple[int, list[dict]]:
    url = f"{URL}?" + urllib.parse.urlencode({
        "q": f'"{phrase}"', "forms": FORMS, "dateRange": "custom",
        "startdt": span[0].isoformat(), "enddt": span[1].isoformat()})
    if get is fetch and not contact():
        raise SourceError("SEC needs a contact address: add the secret CONTACT_EMAIL")
    for attempt in range(4):
        sleep(PAUSE if attempt == 0 else 3 * 2 ** attempt)
        try:
            hits = json.loads(get(url))["hits"]
            return int(hits["total"]["value"]), [h for h in map(_filing, hits["hits"]) if h]
        except SourceError:
            if attempt == 3:
                raise
        except (ValueError, KeyError, TypeError) as e:
            raise SourceError(f"SEC search reply had an unknown layout: {e!r}") from e
    raise AssertionError("unreachable")


def _filing(hit: dict) -> dict | None:
    source = hit.get("_source", {})
    accession, _, name = str(hit.get("_id", "")).partition(":")
    ciks = source.get("ciks") or []
    if not (accession and name and ciks):
        return None
    company = re.sub(r"\s*\((?:CIK[^)]*|[A-Z0-9.,\- ]+)\)", "", (source.get("display_names") or ["Unknown"])[0]).strip()
    return {"company": company, "cik": ciks[0], "form": source.get("form") or source.get("file_type") or "",
            "date": source.get("file_date", ""),
            "url": f"https://www.sec.gov/Archives/edgar/data/{int(ciks[0])}/{accession.replace('-', '')}/{name}"}


def passage(document: str, phrase: str, width: int = 260) -> str | None:
    """The words around the phrase, cut at word boundaries. None if it is not there."""
    text = re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", document)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    found = re.search(r"[\s\-]+".join(map(re.escape, re.split(r"[\s\-]+", phrase))), text, re.I)
    if not found:
        return None
    a, b = max(0, found.start() - width), min(len(text), found.end() + width)
    if a:
        a = text.index(" ", a) + 1
    if b < len(text):
        b = text.rindex(" ", found.end() - 1, b) if " " in text[found.end() - 1:b] else b
    return text[a:b].strip()


def evidence(filings: list[dict], phrase: str, limit: int = 3, get=fetch, sleep=time.sleep) -> list[dict]:
    """Passages from up to `limit` different companies. An unreadable filing is skipped."""
    out, seen = [], set()
    for f in filings[:12]:
        if f["cik"] in seen or not f["url"].lower().endswith((".htm", ".html", ".txt")):
            continue
        sleep(PAUSE)
        try:
            text = passage(get(f["url"]).decode("utf-8", "replace"), phrase)
        except SourceError:
            continue
        if text:
            seen.add(f["cik"])
            out.append({"kind": "filing", "title": f"{f['company']}, {f['form']}, {f['date']}", "text": text, "url": f["url"]})
        if len(out) == limit:
            break
    return out
