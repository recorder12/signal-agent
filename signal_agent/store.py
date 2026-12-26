"""MongoDB: the spending ledger, saved verdicts, baseline weeks and run history."""
from __future__ import annotations

import gzip
import json
import os


def connect():
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        return None
    from pymongo import MongoClient
    return MongoClient(uri, serverSelectionTimeoutMS=20000)["signal_agent"]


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
        return json.loads(gzip.decompress(doc["value"]))

    def __setitem__(self, key: str, value) -> None:
        packed = gzip.compress(json.dumps(value).encode())
        self.c.replace_one({"_id": key}, {"_id": key, "value": packed}, upsert=True)

    def update(self, items: dict) -> None:
        for key, value in items.items():
            self[key] = value
