"""Reads the weekly USPTO files with every newly published patent application. Any failure is a SourceError."""
from __future__ import annotations

import html
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date

from .web import SourceError, agent, fetch

API = "https://api.uspto.gov/api/v1/"
PRODUCT = "APPBLXML"  # front pages of published applications: title, abstract, class and applicant
PAUSE = 3.0           # the bulk files have a limit for each ten seconds


def key() -> str:
    return os.environ.get("USPTO_API_KEY", "").strip()


class _KeepKeyHome(urllib.request.HTTPRedirectHandler):
    """File links lead to another server. The key is for USPTO's own address only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            for name in list(new.headers):
                if name.lower() == "x-api-key":
                    del new.headers[name]
        return new


def call(url: str, body: dict | None = None, timeout: int = 180, sleep=time.sleep) -> bytes:
    if not key():
        raise SourceError("USPTO needs a key: add the secret USPTO_API_KEY")
    opener = urllib.request.build_opener(_KeepKeyHome)
    for wait in (20, 60, None):
        request = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                         headers={"X-API-KEY": key(), "User-Agent": agent(), "Content-Type": "application/json"})
        try:
            with opener.open(request, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if (e.code == 429 or e.code >= 500) and wait:
                sleep(wait)
                continue
            raise SourceError(f"USPTO: HTTP {e.code} {' '.join(e.read(300).decode('utf-8', 'replace').split())}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if wait:
                sleep(wait)
                continue
            raise SourceError(f"USPTO: {e}") from e
    raise SourceError("USPTO did not answer")


def files(start: date, end: date, get=call) -> list[tuple[str, str]]:
    """(publication day, address) of each weekly file, oldest first."""
    raw = get(f"{API}datasets/products/{PRODUCT}?fileDataFromDate={start}&fileDataToDate={end}&includeFiles=true")
    try:
        bag = json.loads(raw)["bulkDataProductBag"][0]["productFileBag"].get("fileDataBag") or []
        found = {}
        for f in bag:
            # A corrected file has the same day and a later release.
            if start.isoformat() <= f["fileDataFromDate"] <= end.isoformat() and f["fileName"].endswith(".zip"):
                old = found.get(f["fileDataFromDate"])
                if old is None or f.get("fileReleaseDate", "") > old.get("fileReleaseDate", ""):
                    found[f["fileDataFromDate"]] = f
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise SourceError(f"USPTO file list had an unknown layout: {e!r}") from e
    return [(day, f["fileDownloadURI"]) for day, f in sorted(found.items())]


def _text(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def _tag(name: str, raw: str) -> str:
    m = re.search(rf"<{name}\b[^>]*>(.*?)</{name}>", raw, re.S)
    return m[1] if m else ""


def parse(raw: str) -> dict | None:
    """One application, or None for a corrected copy of an older one."""
    ref = _tag("publication-reference", raw)
    number, kind, day = (_text(_tag(t, ref)) for t in ("doc-number", "kind", "date"))
    title, main = _text(_tag("invention-title", raw)), _tag("main-cpc", raw)
    if not number or len(day) != 8 or not title:
        raise ValueError("no number, date or title")
    if kind not in ("A1", "P1"):
        return None
    code = "".join(_text(_tag(t, main)) for t in ("section", "class", "subclass"))
    # Companies and universities only. Names of people are not kept.
    who = _text(_tag("orgname", _tag("us-applicants", raw))) or _text(_tag("orgname", _tag("assignees", raw)))
    return {"id": f"US{number}{kind}", "created": f"{day[:4]}-{day[4:6]}-{day[6:]}", "category": code if re.fullmatch(r"[A-HY]\d\d[A-Z]", code) else "none",
            "title": title, "text": _text(_tag("abstract", raw)), "who": who[:80]}


def read_file(address: str, get=call) -> list[dict]:
    try:
        z = zipfile.ZipFile(io.BytesIO(get(address)))
        text = "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.lower().endswith(".xml"))
    except zipfile.BadZipFile as e:
        raise SourceError("USPTO sent a file that is not a zip") from e
    blocks, out, bad = re.split(r"(?=<us-patent-application\b)", text)[1:], [], 0
    for b in blocks:
        try:
            row = parse(b)
        except ValueError:
            bad += 1
            continue
        if row:
            out.append(row)
    if len(out) < 1000 or bad > len(blocks) * 0.02:
        raise SourceError(f"USPTO file had {len(out)} readable applications and {bad} unreadable ones")
    return out


def published(start: date, end: date | None = None, get=call, sleep=time.sleep):
    """One list of applications for each weekly file."""
    for i, (_, address) in enumerate(files(start, end or date.today(), get)):
        if i:
            sleep(PAUSE)
        yield read_file(address, get)


def on_day(day: str, get=call) -> int:
    """USPTO's own search counts what it published that day. Used by the supervisor."""
    raw = get(f"{API}patent/applications/search", {"q": f"applicationMetaData.earliestPublicationDate:{day}", "pagination": {"offset": 0, "limit": 1}})
    return int(json.loads(raw)["count"])


CPC = "https://www.cooperativepatentclassification.org/"


def class_names(get=fetch) -> dict[str, str]:
    """{"H04W": "Wireless communication networks"}, from the official list of the classification."""
    page = get(CPC + "cpcSchemeAndDefinitions/bulk").decode("utf-8", "replace")
    links = sorted(set(re.findall(r'href="([^"]*CPCTitleList\d+\.zip)"', page)))
    if not links:
        raise SourceError("The CPC page has no title list")
    z = zipfile.ZipFile(io.BytesIO(get(urllib.parse.urljoin(CPC, links[-1]))))
    out = {}
    for n in z.namelist():
        for line in z.read(n).decode("utf-8", "replace").splitlines():
            m = re.match(r"([A-HY]\d\d[A-Z])\t+(?:\d+\t+)?(.+)", line)
            if m:
                out[m[1]] = short_title(m[2])
    if len(out) < 500:
        raise SourceError(f"The CPC title list had only {len(out)} classes")
    return out


def short_title(text: str) -> str:
    """"PICTORIAL COMMUNICATION, e.g. TELEVISION" becomes "Pictorial communication"."""
    for _ in range(2):  # brackets inside brackets
        text = re.sub(r"\([^()]*\)|\{[^{}]*\}|\[[^\[\]]*\]", " ", text)
    text = re.sub(r",? e\.g\. [^,;]*(?:,(?! e\.g\.)[^,;]*)*?, (?=FOR |OF |IN |TO )", " ", text)
    parts = re.split(r";", re.split(r",? e\.g\.|, i\.e\.", text)[0])
    text = parts[0] if len(parts[0].strip()) > 14 or len(parts) == 1 else f"{parts[0].strip()};{parts[1]}"
    text = re.sub(r"\s+", " ", text).strip(" ,.")
    return text[:1].upper() + text[1:].lower() if text else ""
