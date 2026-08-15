import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"

ALL_FIXTURES = [
    "normal_events.json",
    "duplicate_events.json",
    "late_events.json",
    "conflicting_events.json",
    "missing_events.json",
    "mixed_events.json",
]


def load(name):
    return json.loads((FIXTURES / name).read_text())


def run_stream(client, events):
    client.post("/reset")
    for e in events:
        client.post("/events", json=e)

    rider_ids = sorted({e["rider_id"] for e in events})
    return {rider_id: client.get(f"/decisions/{rider_id}").get_json() for rider_id in rider_ids}


def test_replay_is_deterministic_for_every_fixture(client):
    for fixture_name in ALL_FIXTURES:
        events = load(fixture_name)
        run1 = run_stream(client, events)
        run2 = run_stream(client, events)
        assert run1 == run2, f"Replay mismatch for {fixture_name}"


def test_replay_out_of_order_matches_in_order(client):
    events = load("mixed_events.json")
    reversed_events = list(reversed(events))

    forward = run_stream(client, events)
    backward = run_stream(client, reversed_events)

    assert forward == backward


def test_duplicated_stream_matches_single_stream(client):
    """Sending every event twice (simulating network retries) must not
    change the final decisions -- proves end-to-end idempotency."""
    events = load("mixed_events.json")
    once = run_stream(client, events)
    twice = run_stream(client, events + events)

    assert once == twice


def test_shuffled_within_timestamp_group_is_stable(client):
    """Events at the *same* timestamp for the same rider may arrive in any
    relative order; the reconciled decision must not depend on it."""
    events = load("conflicting_events.json")
    shuffled = events[::-1]

    forward = run_stream(client, events)
    backward = run_stream(client, shuffled)

    assert forward == backward
