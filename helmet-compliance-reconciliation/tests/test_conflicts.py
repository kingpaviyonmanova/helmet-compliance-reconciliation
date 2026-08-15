def post_event(client, event):
    return client.post("/events", json=event)


def test_higher_confidence_wins(client):
    ts = "2026-01-01T11:00:00Z"
    post_event(client, {"camera_id": "CAM02", "timestamp": ts, "rider_id": "R3", "helmet_detected": False, "confidence": 0.6})
    r = post_event(client, {"camera_id": "CAM01", "timestamp": ts, "rider_id": "R3", "helmet_detected": True, "confidence": 0.9})

    decision = r.get_json()["decision"]
    assert decision["compliance"] is True
    assert len(decision["evidence"]) == 2


def test_tie_break_by_lower_camera_id(client):
    ts = "2026-01-01T11:05:00Z"
    post_event(client, {"camera_id": "CAM09", "timestamp": ts, "rider_id": "R4", "helmet_detected": False, "confidence": 0.8})
    r = post_event(client, {"camera_id": "CAM02", "timestamp": ts, "rider_id": "R4", "helmet_detected": True, "confidence": 0.8})

    decision = r.get_json()["decision"]
    assert decision["compliance"] is True  # "CAM02" < "CAM09" lexicographically


def test_conflict_resolution_is_order_independent(client):
    ts = "2026-01-01T11:10:00Z"
    forward_events = [
        {"camera_id": "CAM03", "timestamp": ts, "rider_id": "R5", "helmet_detected": True, "confidence": 0.70},
        {"camera_id": "CAM01", "timestamp": ts, "rider_id": "R5", "helmet_detected": False, "confidence": 0.75},
        {"camera_id": "CAM02", "timestamp": ts, "rider_id": "R5", "helmet_detected": False, "confidence": 0.75},
    ]
    last = None
    for e in forward_events:
        last = post_event(client, e)

    assert last.get_json()["decision"]["compliance"] is False


def test_reason_string_mentions_conflict_when_cameras_disagree(client):
    ts = "2026-01-01T11:15:00Z"
    post_event(client, {"camera_id": "CAM01", "timestamp": ts, "rider_id": "R6", "helmet_detected": True, "confidence": 0.9})
    r = post_event(client, {"camera_id": "CAM02", "timestamp": ts, "rider_id": "R6", "helmet_detected": False, "confidence": 0.4})

    assert "Conflict resolved" in r.get_json()["decision"]["reason"]
