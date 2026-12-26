"""Reads each new source a little and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import io
import re
import sys
import zipfile
from collections import Counter
from datetime import date, timedelta

from . import uspto
from .web import fetch


def week() -> str:
    day, address = uspto.files(date.today() - timedelta(days=9), date.today())[-1]
    rows = uspto.read_file(address)
    classes = Counter(r["category"] for r in rows).most_common(45)
    return (f"{day}: {len(rows)} read, search says {uspto.on_day(day)}. No abstract {sum(not r['text'] for r in rows)}, no class {sum(r['category'] == 'none' for r in rows)}, "
            f"no organisation {sum(not r['who'] for r in rows)}. {classes} {rows[0]} {rows[3000]}")


def old() -> str:
    found = uspto.files(date(2023, 12, 1), date.today())
    rows = uspto.read_file(found[0][1])
    return f"{len(found)} files from {found[0][0]}. First: {len(rows)} read, no class {sum(r['category'] == 'none' for r in rows)}, no organisation {sum(not r['who'] for r in rows)}, {rows[5]}"


def names() -> str:
    d = uspto.class_names()
    return f"{len(d)} {[(c, d.get(c)) for c in 'G06F G06N H04L H04W H10D H10B H01L A61K A61B G06T G06V G06Q H01M B60W G16H C12N G02B H05K G01N B25J'.split()]}"


def page() -> str:
    text = fetch(uspto.CPC + "cpcSchemeAndDefinitions/bulk").decode("utf-8", "replace")
    links = re.findall(r'href="([^"]*itle[^"]*\.zip)"', text)
    raw = fetch(__import__("urllib.parse").parse.urljoin(uspto.CPC, links[-1])) if links else b""
    z = zipfile.ZipFile(io.BytesIO(raw))
    return f"{links} {z.namelist()[:4]} {z.read(z.namelist()[-1]).decode('utf-8', 'replace').splitlines()[:6]!r}"


def main() -> int:
    failed = 0
    for name, job in (("Week", week), ("Old", old), ("CPC page", page), ("CPC names", names)):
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
