"""Entry point: python -m signal_agent.run layer-3"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import activity, layer_3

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
    parser.add_argument("job", choices=["layer-3"])
    parser.parse_args()
    path = DATA / "layer_3.json"
    previous = json.loads(path.read_text()) if path.exists() else None
    result = layer_3.run(previous)
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    activity.append(DATA / "activity.json", activity.layer_3_events(previous, result))
    save_to_mongo(result)
    for name, source in result["sources"].items():
        print(name, source["status"], source.get("message", ""))
    return 0 if any(s["status"] == "ok" for s in result["sources"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
