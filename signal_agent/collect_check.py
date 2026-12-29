"""Tries possible new sources once and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections import Counter

from . import funding, store
from .web import fetch, fetch_start

INC = re.compile(r"\b(inc|incorporated|corp|corporation|co)\b\.?\s*$", re.I)
KEEP = {"Other Technology", "Computers", "Telecommunications", "Biotechnology", "Pharmaceuticals", "Other Health Care", "Manufacturing", "Other Energy", "Energy Conservation", "Environmental Services", "Electric Utilities", "Business Services", "Other"}


def yc() -> str:
    rows = json.loads(fetch("https://yc-oss.github.io/api/companies/all.json"))
    young = [r for r in rows if r.get("status") == "Active" and re.search(r"202[2-6]", str(r.get("batch")))]
    return f"{len(rows)} rows, {len(young)} active since 2022. Status {Counter(r.get('status') for r in rows)}. Batches {Counter(r.get('batch') for r in rows).most_common(12)}. Fields {sorted(rows[-1])}. Example {json.dumps(rows[-1])[:900]}"


def sbir() -> str:
    url = "https://data.www.sbir.gov/mod_awarddatapublic_no_abstract/award_data_no_abstract.csv"
    text = fetch_start(url, 9_000_000).decode("utf-8", "replace")
    rows = list(csv.DictReader(io.StringIO(text)))[:-1]
    return f"{len(rows)} rows in 9 MB. Years {Counter(r.get('Award Year') for r in rows).most_common(6)}. Fields {list(rows[0])}. Example {json.dumps({k: v for k, v in rows[0].items() if not re.search('name|contact|phone|email|address|title', k, re.I)})[:700]}"


def raises() -> str:
    weeks = store.MongoDict(store.connect().raise_weeks)
    keys = sorted(d["_id"] for d in weeks.c.find({}, {"_id": 1}))[-104:]
    rows = [r for k in keys for r in weeks[k]]
    firms = [r for r in rows if funding.is_company(r)]
    good = [r for r in firms if r["industry"] in KEEP and INC.search(re.sub(r"[.,]", "", r["name"])) and (not r["founded"] or r["founded"] >= 2016) and r["sold"] >= 100_000]
    names = {}
    for r in good:
        names.setdefault(r["cik"], []).append(r)
    young = [v for v in names.values() if any(r["founded"] >= 2020 for r in v)]
    total = [sum(r["sold"] for r in v) for v in young]
    return (f"{len(rows)} raises in {len(keys)} weeks, {len(firms)} companies, {len(good)} kept, {len(names)} firms, {len(young)} founded since 2020, "
            f"of these {sum(500_000 <= t <= 40_000_000 for t in total)} with 0.5 to 40 million, twice {sum(len(v) > 1 for v in young)}. No year {sum(not r['founded'] for r in firms)}. "
            f"Industries {Counter(v[0]['industry'] for v in young).most_common(14)}. Fields {sorted(rows[-1])}. Examples {[(v[-1]['name'], v[-1]['state'], v[-1]['industry'], v[-1]['founded'], v[-1]['sold']) for v in young[-1:-1600:-40]]}")


def pages() -> str:
    notes, out = store.MongoDict(store.connect().raise_notes), Counter()
    bad = []
    for d in list(notes.c.find({}, {"_id": 1}))[:60]:
        if d["_id"].endswith("tries"):
            continue
        for s in (notes[d["_id"]].get("sources") or [])[:2]:
            try:
                size = len(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", fetch_start(s["url"], 1_500_000, 20).decode("utf-8", "replace"), flags=re.S).split())
                out["words" if size > 120 else "nearly empty"] += 1
                if size <= 120:
                    bad.append(s["url"][:60])
            except Exception as e:
                out["refused"] += 1
                bad.append(f"{s['url'][:60]} {str(e)[-40:]}")
    return f"{dict(out)} {bad[:25]}"


def form() -> str:
    text = fetch_start("https://www.sec.gov/files/structureddata/data/form-d-data-sets/2026q3_d.zip", 1000, 20)
    return f"zip {len(text)}"


if __name__ == "__main__":
    bad = 0
    for name, job in {"YC": yc, "SBIR": sbir, "Raises": raises, "Pages": pages, "Form": form}.items():
        try:
            print(f"::notice title={name}::{job()[:3900]}")
        except Exception as e:
            bad += 1
            print(f"::warning title={name}::{type(e).__name__} {str(e)[:500]}")
    sys.exit(0)
