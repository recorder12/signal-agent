"""One way to read a public page. Any failure is a SourceError, never an empty result."""
from __future__ import annotations

import http.client
import os
import re
import urllib.error
import urllib.parse
import urllib.request


class SourceError(Exception):
    pass


def contact() -> str:
    """A real address, kept in GitHub Secrets because this repository is public."""
    return os.environ.get("CONTACT_EMAIL", "").strip()


def agent() -> str:
    # SEC and arXiv ask automated readers to say who they are. SEC wants "Name email".
    return f"Signal Agent {contact() or 'https://github.com/recorder12/signal-agent'}"


def fetch_start(url: str, limit: int | None, timeout: int = 90) -> bytes:
    """The first `limit` bytes of a page, or all of it."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": agent()})
        with urllib.request.urlopen(request, timeout=timeout) as r:
            return r.read() if limit is None else r.read(limit)
    except urllib.error.HTTPError as e:
        reason = " ".join(re.sub(r"<[^>]+>", " ", e.read(3000).decode("utf-8", "replace")).split())[:300]
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc}: HTTP {e.code} {reason}") from e
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc}: {e}") from e


def fetch(url: str, timeout: int = 90) -> bytes:
    return fetch_start(url, None, timeout)
