#!/usr/bin/env python3
"""Simulate a camera feed by POSTing events from a fixture file to the API.

Usage:
    python scripts/simulate_camera.py fixtures/late_events.json
    python scripts/simulate_camera.py fixtures/mixed_events.json \\
        --url http://localhost:5000 --shuffle --delay 0.05
"""
import argparse
import json
import random
import time

import requests


def load_events(path: str) -> list:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate a camera event stream")
    parser.add_argument("fixture", help="Path to a JSON fixture file (list of events)")
    parser.add_argument("--url", default="http://localhost:5000", help="Base URL of the API")
    parser.add_argument("--shuffle", action="store_true", help="Shuffle events to simulate out-of-order arrival")
    parser.add_argument("--delay", type=float, default=0.0, help="Delay in seconds between events")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for shuffling (reproducibility)")
    args = parser.parse_args()

    events = load_events(args.fixture)
    if args.shuffle:
        random.Random(args.seed).shuffle(events)

    for i, event in enumerate(events, start=1):
        resp = requests.post(f"{args.url}/events", json=event, timeout=5)
        status = resp.json().get("status") if resp.ok else resp.text
        print(
            f"[{i}/{len(events)}] {event['camera_id']} rider={event['rider_id']} "
            f"ts={event['timestamp']} -> HTTP {resp.status_code} ({status})"
        )
        if args.delay:
            time.sleep(args.delay)


if __name__ == "__main__":
    main()
