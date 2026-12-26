"""Reads each new source a little and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import json
import sys
import urllib.request

from .web import agent, fetch

CODES = "000000 100000 110099 230000 300000 400000 420000 440000 480099 510000 510099 520000 530000 540099 600000 610000 620000 700000 710000 720000 810000 900000".split()


def names() -> str:
    return fetch("https://download.bls.gov/pub/time.series/jt/jt.industry").decode()


def openings() -> str:
    body = {"seriesid": [f"JTS{c}000000000JOL" for c in CODES], "startyear": "2024", "endyear": "2026"}
    request = urllib.request.Request("https://api.bls.gov/publicAPI/v1/timeseries/data/", data=json.dumps(body).encode(),
                                     headers={"User-Agent": agent(), "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as r:
        d = json.loads(r.read())
    return f"{d['status']} {d['message']} " + " ; ".join(f"{s['seriesID']} {len(s['data'])} {[(x['year'], x['period'], x['value'], x['footnotes']) for x in s['data'][:2]]}" for s in d["Results"]["series"])


def fred() -> str:
    return " | ".join(fetch(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={i}&cosd=2026-09-01").decode()[-160:] for i in ("IHLIDXUS", "IHLIDXUSTPSOFTDEVE", "JTSJOL", "JTS510000000000000JOL"))


def main() -> int:
    failed = 0
    for name, job in (("BLS industries", names), ("BLS openings", openings), ("FRED", fred)):
        try:
            text = " ".join(job().split())
            for i in range(0, min(len(text), 9000), 3000):
                print(f"::notice title={name}::{text[i:i + 3000]}")
        except Exception as e:
            failed = 1
            print(f"::error title={name}::{type(e).__name__}: {e}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
