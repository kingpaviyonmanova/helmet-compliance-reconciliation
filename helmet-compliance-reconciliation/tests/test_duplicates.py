import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def post_event(client, event):
    return client.post("/events", json=event)


def test_exact_duplicate_is_ignored(client):
    event = {
        "camera_id": "CAM01",
        "timestamp": "2026-01-01T10:00:00Z",
        "rider_id": "R1",
        "helmet_detected": True,
        "confidence": 0.9,
    }
    r1 = post_event(client, event)
    assert r1.status_code == 200
    assert r1.get_json()["status"] == "accepted"

    r2 = post_event(client, event)
    assert r2.status_code == 200
    assert r2.get_json()["status"] == "duplicate_ignored"

    decisions = client.get("/decisions/R1").get_json()
    assert len(decisions) == 1


def test_duplicate_with_different_timestamp_format_is_still_deduped(client):
    """CAM02's second copy uses '+00:00' instead of 'Z' -- normalization
    should still treat it as the same event."""
    r1 = post_event(client, {
        "camera_id": "CAM02", "timestamp": "2026-01-01T10:00:05Z",
        "rider_id": "R2", "helmet_detected": False, "confidence": 0.8,
    })
    r2 = post_event(client, {
        "camera_id": "CAM02", "timestamp": "2026-01-01T10:00:05+00:00",
        "rider_id": "R2", "helmet_detected": False, "confidence": 0.8,
    })
    assert r1.get_json()["status"] == "accepted"
    assert r2.get_json()["status"] == "duplicate_ignored"

    decisions = client.get("/decisions/R2").get_json()
    assert len(decisions) == 1


def test_duplicate_fixture_file_produces_one_decision_per_timestamp(client):
    events = json.loads((FIXTURES / "duplicate_events.json").read_text())
    for event in events:
        post_event(client, event)

    rider_ids = {e["rider_id"] for e in events}
    for rider_id in rider_ids:
        decisions = client.get(f"/decisions/{rider_id}").get_json()
        timestamps = [d["timestamp"] for d in decisions]
        assert len(timestamps) == len(set(timestamps))
