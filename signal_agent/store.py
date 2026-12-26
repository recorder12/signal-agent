"""MongoDB: the spending ledger, saved verdicts, baseline weeks and run history."""
from __future__ import annotations

import gzip
import json
import lzma
import os


def connect():
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        return None
    from pymongo import MongoClient
    return MongoClient(uri, serverSelectionTimeoutMS=20000)["signal_agent"]


def pack(value) -> bytes:
    """Sorted keys next to each other share most letters, which saves about 40% over plain gzip."""
    return lzma.compress(json.dumps(value, sort_keys=True, separators=(",", ":")).encode(), preset=6)


def unpack(data: bytes):
    return json.loads(gzip.decompress(data) if data[:2] == b"\x1f\x8b" else lzma.decompress(data))


class MongoDict:
    """The few dict operations the agents need. Values are compressed JSON."""

    def __init__(self, collection):
        self.c = collection

    def __contains__(self, key: str) -> bool:
        return self.c.find_one({"_id": key}, {"_id": 1}) is not None

    def __getitem__(self, key: str):
        doc = self.c.find_one({"_id": key})
        if doc is None:
            raise KeyError(key)
        return unpack(doc["value"])

    def __setitem__(self, key: str, value) -> None:
        packed = pack(value)
        self.c.replace_one({"_id": key}, {"_id": key, "value": packed}, upsert=True)

    def compact(self) -> int:
        """Packs again what an older version stored in a larger form."""
        done = 0
        for key in [d["_id"] for d in self.c.find({}, {"_id": 1})]:
            doc = self.c.find_one({"_id": key})
            if doc and doc["value"][:2] == b"\x1f\x8b":
                self[key] = unpack(doc["value"])
                done += 1
        return done

    def update(self, items: dict) -> None:
        for key, value in items.items():
            self[key] = value
