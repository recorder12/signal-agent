"""Shows how the official files planned for Layer 4 are built. Uses no model and saves nothing."""
from __future__ import annotations

import io
import re
import sys
import zipfile

from .web import fetch


def say(name: str, text: str) -> None:
    text = " ".join(text.split())
    for i in range(0, min(len(text), 9000), 3000):
        print(f"::notice title={name}::{text[i:i + 3000]}")


def main() -> int:
    for f in ("wp", "pc"):
        page = fetch(f"https://download.bls.gov/pub/time.series/{f}/").decode()
        say(f"{f} files", " ; ".join(re.sub(r"<[^>]+>", "", x).strip() for x in page.split("<br>")))
    for u in ("wp/wp.series", "wp/wp.data.0.Current", "pc/pc.data.0.Current"):
        try:
            raw = fetch(f"https://download.bls.gov/pub/time.series/{u}").decode()
            lines = raw.splitlines()
            say(u, f"{len(raw)} bytes {len(lines)} lines: " + " // ".join(lines[:5] + lines[-3:]))
        except Exception as e:
            say(u, str(e))
    z = zipfile.ZipFile(io.BytesIO(fetch("https://www.census.gov/econ_getzippedfile/?programCode=M3")))
    text = z.read("M3-mf.csv").decode("latin-1").splitlines()
    heads = [i for i, l in enumerate(text) if re.fullmatch(r"[A-Z][A-Z \-]+,*", l.strip())]
    say("M3 shape", f"{z.namelist()} {len(text)} lines; heads {[(i, text[i]) for i in heads]} ; data {text[heads[-1]:heads[-1] + 6] if heads else text[:5]} ; end {text[-2:]}")
    say("M3 names", " / ".join(text[: heads[-1] if heads else 200])[:8900])
    say("G17 names", " / ".join(dict.fromkeys(m for m in re.findall(r'"([A-Z0-9.]+: [^"]+)"', fetch("https://www.federalreserve.gov/releases/g17/ipdisk/utl_sa.txt").decode("latin-1")))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
