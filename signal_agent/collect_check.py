"""Finds out why the orders file could not be read. Uses no model and saves nothing."""
from __future__ import annotations

import csv
import io
import sys
import zipfile
from collections import Counter

from .shortage import M3
from .web import fetch


def main() -> int:
    z = zipfile.ZipFile(io.BytesIO(fetch(M3)))
    text = z.read("M3-mf.csv").decode("latin-1").splitlines()
    rows = list(csv.reader(text))
    start = next(i for i, r in enumerate(rows) if r and r[0].strip() == "DATA")
    seen = Counter((r[1], r[2], r[4]) for r in rows[start + 2:] if len(r) == 6 and r[2] in ("1", "3", "9"))
    print(f"::notice title=M3::{rows[0]} {rows[2:5]} {[r for r in rows if len(r) == 1][:12]} rows {len(rows) - start} "
          f"UO categories {sorted({int(c) for c, t, a in seen if t == '3'})} adj {sorted({a for c, t, a in seen})} US {sorted({int(c) for c, t, a in seen if t == '9'})} {rows[start + 2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
