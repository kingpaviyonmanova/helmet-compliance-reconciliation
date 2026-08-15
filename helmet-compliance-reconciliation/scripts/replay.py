#!/usr/bin/env python3
"""Replay an event stream against the running API and verify that it produces
deterministic, idempotent output.

The same fixture file(s) are sent through the API twice (with in-memory
state reset between runs, via POST /reset). The resulting decisions from
each run are diffed -- if they are identical, replay determinism holds.

Usage:
    python scripts/replay.py fixtures/mixed_events.json
    python scripts/replay.py fixtures/*.json --url http://localhost:5000
    python scripts/replay.py fixtures/mixed_events.json --also-duplicate
"""
import argparse
import json
import sys
from pathlib import Path

import requests


def load_events(paths) -> list:
    events = []
    for p in paths:
        with open(p, "r", encoding="utf-8") as f:
            events.extend(json.load(f))
    return events


def rider_ids_from_events(events) -> list:
    return sorted({e["rider_id"] for e in events})


def run_once(base_url: str, events: list) -> dict:
    requests.post(f"{base_url}/reset", timeout=5)
    for event in events:
        requests.post(f"{base_url}/events", json=event, timeout=5)

    result = {}
    for rider_id in rider_ids_from_events(events):
        resp = requests.get(f"{base_url}/decisions/{rider_id}", timeout=5)
        result[rider_id] = resp.json()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay events and verify idempotency/determinism")
    parser.add_argument("fixtures", nargs="+", help="One or more fixture JSON files")
    parser.add_argument("--url", default="http://localhost:5000", help="Base URL of the API")
    parser.add_argument(
        "--also-duplicate",
        action="store_true",
        help="Also append a duplicated copy of every event, to further prove idempotency",
    )
    parser.add_argument("--output", default="logs/replay_result.json", help="Where to write final decisions")
    args = parser.parse_args()

    events = load_events(args.fixtures)
    if args.also_duplicate:
        events = events + events

    print(f"Loaded {len(events)} events from {len(args.fixtures)} fixture file(s)")

    print("Run 1...")
    run1 = run_once(args.url, events)
    print("Run 2 (replay)...")
    run2 = run_once(args.url, events)

    if run1 == run2:
        print("PASS: replay produced identical decisions across both runs.")
    else:
        print("FAIL: replay produced DIFFERENT decisions -- determinism is broken.")
        sys.exit(1)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(run1, f, indent=2, sort_keys=True)
    print(f"Final decisions written to {args.output}")


if __name__ == "__main__":
    main()
