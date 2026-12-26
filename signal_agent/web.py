"""One way to read a public page. Any failure is a SourceError, never an empty result."""
from __future__ import annotations

import os
import re
import urllib.error
import urllib.parse
import urllib.request


class SourceError(Exception):
    pass


def agent() -> str:
    # SEC and arXiv ask automated readers to say who they are. SEC wants "Name email".
    contact = os.environ.get("CONTACT") or "recorder12@users.noreply.github.com"
    return f"Signal Agent {contact}"


def fetch(url: str, timeout: int = 90) -> bytes:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": agent()})
        with urllib.request.urlopen(request, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        reason = " ".join(re.sub(r"<[^>]+>", " ", e.read(3000).decode("utf-8", "replace")).split())[:300]
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc}: HTTP {e.code} {reason}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc}: {e}") from e
