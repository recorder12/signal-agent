"""Entry point: python -m signal_agent.run layer-c"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import layer_c

DATA = Path(__file__).resolve().parent.parent / "web" / "data"


def save_to_mongo(document: dict) -> None:
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        print("MONGODB_URI not set: wrote the JSON file only")
        return
    from pymongo import MongoClient
    db = MongoClient(uri, serverSelectionTimeoutMS=15000)["signal_agent"]
    db.layer_runs.insert_one(dict(document))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("job", choices=["layer-c"])
    parser.parse_args()
    path = DATA / "layer_c.json"
    previous = json.loads(path.read_text()) if path.exists() else None
    result = layer_c.run(previous)
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    save_to_mongo(result)
    for name, source in result["sources"].items():
        print(name, source["status"], source.get("message", ""))
    return 0 if any(s["status"] == "ok" for s in result["sources"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
