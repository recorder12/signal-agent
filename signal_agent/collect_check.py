"""Reads each new source a little and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import csv
import io
import sys
import zipfile
from datetime import date, timedelta

from . import filings
from .web import fetch


def zipped() -> str:
    raw = fetch("https://www.sec.gov/files/datastandardsinnovation/data/form-d-data-sets/2026q3_d.zip")
    z = zipfile.ZipFile(io.BytesIO(raw))
    out = [f"{len(raw)} bytes", str([(i.filename, i.file_size) for i in z.infolist()])]
    for i in z.infolist():
        if i.filename.upper().endswith(("SUBMISSION.TSV", "ISSUERS.TSV", "OFFERING.TSV")):
            rows = csv.DictReader(io.TextIOWrapper(z.open(i), "utf-8", errors="replace"), delimiter="\t")
            first = next(rows)
            out.append(f"{i.filename}: {dict(list(first.items())[:60])}")
    return " || ".join(out)


def daily() -> str:
    days = filings.listed_days(date.today() - timedelta(days=10), date.today())
    lines = [l.split("|") for l in fetch(f"{filings.quarter(days[-1])}/master.{days[-1]:%Y%m%d}.idx").decode("latin-1").splitlines() if l.count("|") == 4]
    found = [l for l in lines if l[2] in ("D", "D/A")]
    text = fetch(f"{filings.BASE}/{next(l for l in found if l[2] == 'D')[4]}").decode("utf-8", "replace")
    return f"{days[-1]}: {sum(l[2] == 'D' for l in found)} D, {len(found)} with changes. {text[text.find('<edgarSubmission'):][:6000]}"


def main() -> int:
    failed = 0
    for name, job in (("Form D zip", zipped), ("Form D day", daily)):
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
