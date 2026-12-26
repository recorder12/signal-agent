"""arXiv: every new paper, through its bulk metadata service (OAI-PMH)."""
from __future__ import annotations

import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from typing import Iterator

from .web import SourceError, fetch

URL = "https://oaipmh.arxiv.org/oai"
OAI = "{http://www.openarchives.org/OAI/2.0/}"
AX = "{http://arxiv.org/OAI/arXivRaw/}"
PAUSE = 3.1  # arXiv asks for three seconds between calls


def _call(params: dict, get=fetch, sleep=time.sleep) -> ET.Element:
    url = f"{URL}?{urllib.parse.urlencode(params)}"
    for attempt in range(6):
        sleep(PAUSE if attempt == 0 else min(300, 20 * 2 ** attempt))
        try:
            return ET.fromstring(get(url))
        except SourceError as e:
            if attempt == 5:
                raise
            print(f"arXiv: {str(e)[:100]}, trying again")
        except ET.ParseError as e:
            if attempt == 5:
                raise SourceError(f"arXiv reply was not valid XML: {e}") from e
    raise AssertionError("unreachable")


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _paper(record: ET.Element) -> dict | None:
    m = record.find(f"{OAI}metadata/{AX}arXivRaw")
    if m is None:  # a withdrawn record has no metadata
        return None
    get = lambda tag: _clean(m.findtext(AX + tag))
    # The first version is the day the paper was new. Other dates move when a paper is edited.
    first = next((v.findtext(f"{AX}date") for v in m.findall(f"{AX}version") if v.get("version") == "v1"), None)
    if not (get("id") and first and get("categories")):
        return None
    return {"id": get("id"), "created": parsedate_to_datetime(first).date().isoformat(), "category": get("categories").split()[0],
            "title": get("title"), "text": get("abstract")}


def changed(start: date, end: date | None = None, get=fetch, sleep=time.sleep) -> Iterator[list[dict]]:
    """Pages of papers added or changed in arXiv between two days, whenever they were first submitted."""
    params = {"verb": "ListRecords", "metadataPrefix": "arXivRaw", "from": start.isoformat()}
    if end:
        params["until"] = end.isoformat()
    while True:
        root = _call(params, get, sleep)
        error = root.find(f"{OAI}error")
        if error is not None:
            if error.get("code") == "noRecordsMatch":
                return
            raise SourceError(f"arXiv: {error.get('code')} {_clean(error.text)[:120]}")
        records = root.find(f"{OAI}ListRecords")
        if records is None:
            raise SourceError("arXiv reply had no record list")
        yield [p for p in map(_paper, records.findall(f"{OAI}record")) if p]
        token = _clean(records.findtext(f"{OAI}resumptionToken"))
        if not token:
            return
        params = {"verb": "ListRecords", "resumptionToken": token}


def category_names(get=fetch, sleep=time.sleep) -> dict[str, str]:
    """{"cs.CV": "Computer Vision and Pattern Recognition", ...} from arXiv's own list."""
    names, params = {}, {"verb": "ListSets"}
    while True:
        root = _call(params, get, sleep)
        for s in root.iter(f"{OAI}set"):
            parts = (s.findtext(f"{OAI}setSpec") or "").split(":")
            code = f"{parts[1]}.{parts[2]}" if len(parts) == 3 else parts[-1]
            names[code] = _clean(s.findtext(f"{OAI}setName"))
        token = _clean(root.findtext(f"{OAI}ListSets/{OAI}resumptionToken"))
        if not token:
            break
        params = {"verb": "ListSets", "resumptionToken": token}
    if len(names) < 50:
        raise SourceError("arXiv category list looks incomplete")
    return names
