"""Reads each new source a little and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

from .web import agent

API = "https://api.uspto.gov/api/v1/"


def call(path: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None,
                                     headers={"X-API-KEY": os.environ.get("USPTO_API_KEY", "").strip(), "User-Agent": agent(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=90) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {e.read(400).decode('utf-8', 'replace')}") from e


def key() -> str:
    n = len(os.environ.get("USPTO_API_KEY", "").strip())
    return f"The key is {'set' if n else 'MISSING'}."


def products() -> str:
    d = call("datasets/products/search?q=patent&limit=100")
    return f"{d.get('count')} " + " | ".join(f"{p.get('productIdentifier')}: {p.get('productTitleText')} [{p.get('productFrequencyText')}, {p.get('productFromDate')} to {p.get('productToDate')}, {p.get('productFileTotalQuantity')} files]"
                                              for p in d.get("bulkDataProductBag", []))


def files(product: str) -> str:
    d = call(f"datasets/products/{product}?fileDataFromDate=2026-11-01&fileDataToDate=2026-12-26&includeFiles=true")
    return json.dumps(d)[:2800]


def search() -> str:
    d = call("patent/applications/search", {"q": "applicationMetaData.earliestPublicationDate:2026-12-17", "pagination": {"offset": 0, "limit": 1}})
    return f"{d.get('count')} found. {json.dumps(d)[:2600]}"


def main() -> int:
    failed = 0
    for name, job in (("Key", key), ("Products", products), ("APPBLXML", lambda: files("APPBLXML")), ("PTBLXML", lambda: files("PTBLXML")), ("Search", search)):
        try:
            text = " ".join(job().split())
            for i in range(0, min(len(text), 9000), 3000):
                print(f"::notice title={name}::{text[i:i + 3000]}")
        except Exception as e:
            failed = 1
            print(f"::error title={name}::{type(e).__name__}: {str(e)[:500]}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
