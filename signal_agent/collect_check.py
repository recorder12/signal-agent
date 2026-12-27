"""Tries the sources planned for Layer 4 once and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import json
import sys
import time

from .web import fetch

PLAIN = ["https://download.bls.gov/pub/time.series/wp/", "https://download.bls.gov/pub/time.series/pc/", "https://download.bls.gov/pub/time.series/wp/wp.item",
         "https://www.federalreserve.gov/releases/g17/ipdisk/utl_sa.txt", "https://www.census.gov/econ_datasets/", "https://www.census.gov/econ/currentdata/datasets/M3ADV-mf.zip", "https://www.census.gov/econ_getzippedfile/?programCode=M3",
         "https://www.census.gov/econ/currentdata/datasets/", "https://api.census.gov/data/timeseries/eits/m3?get=cell_value,data_type_code,time_slot_id,error_data,category_code,seasonally_adj&time=2026-10"]


def pages() -> str:
    out = []
    for u in PLAIN:
        time.sleep(1)
        try:
            raw = fetch(u)
            out.append(f"{u[8:]} {len(raw)} bytes: {raw[:350]!r}" if len(raw) < 3_000_000 else f"{u[8:]} {len(raw)} bytes {raw[:120]!r}")
        except Exception as e:
            out.append(f"{u[8:]} {str(e)[:120]}")
    return " | ".join(out)


def filings() -> str:
    out = []
    for q in ("supply shortage", "capacity constrained", "longer lead times", "supply constraints", "sold out", "on allocation", "demand exceeds supply", "extended lead times", "component shortages"):
        for a, b in (("2026-10-01", "2026-12-26"), ("2025-10-01", "2025-12-26")):
            time.sleep(0.3)
            try:
                d = json.loads(fetch(f"https://efts.sec.gov/LATEST/search-index?q=%22{q.replace(' ', '%20')}%22&forms=10-Q,10-K,8-K&dateRange=custom&startdt={a}&enddt={b}"))
                h = d["hits"]
                out.append(f"{q} {a[:4]}: {h['total']}" + (f" {json.dumps(h['hits'][0]['_source'])[:500]} {list(d.get('aggregations', {}))}" if q == "supply shortage" and a[:4] == "2026" else ""))
            except Exception as e:
                out.append(f"{q} {str(e)[:100]}")
    return " | ".join(out)


def news() -> str:
    out = []
    for q in ("%22supply%20shortage%22", "%22in%20short%20supply%22", "%22shortage%20of%22%20sourcecountry:US"):
        time.sleep(6)
        try:
            d = json.loads(fetch(f"https://api.gdeltproject.org/api/v2/doc/doc?query={q}%20sourcelang:english&mode=artlist&maxrecords=250&timespan=7d&format=json"))
            a = d.get("articles", [])
            out.append(f"{q} {len(a)} articles, {len({x['domain'] for x in a})} sites: {[x['title'][:90] for x in a[:12]]}")
        except Exception as e:
            out.append(f"{q} {str(e)[:150]}")
    return " | ".join(out)


def main() -> int:
    for name, job in (("Numbers", pages), ("Filings", filings), ("News", news)):
        text = " ".join(job().split())
        for i in range(0, min(len(text), 12000), 3000):
            print(f"::notice title={name}::{text[i:i + 3000]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
