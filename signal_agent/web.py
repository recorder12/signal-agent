"""One way to read a public page. Any failure is a SourceError, never an empty result."""
from __future__ import annotations

import os
import urllib.error
import urllib.parse
import urllib.request


class SourceError(Exception):
    pass


def agent() -> str:
    # SEC and arXiv ask automated readers to say who they are.
    contact = os.environ.get("CONTACT") or "recorder12@users.noreply.github.com"
    return f"SignalAgent/1.0 (https://github.com/recorder12/signal-agent) {contact}"


def fetch(url: str, timeout: int = 90) -> bytes:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": agent()})
        with urllib.request.urlopen(request, timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc}: {e}") from e
