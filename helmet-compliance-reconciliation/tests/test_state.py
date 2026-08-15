def post_event(client, event):
    return client.post("/events", json=event)


def test_missing_field_rejected(client):
    r = post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T12:00:00Z",
        "rider_id": "R6", "helmet_detected": True,
    })
    assert r.status_code == 400


def test_invalid_timestamp_rejected(client):
    r = post_event(client, {
        "camera_id": "CAM01", "timestamp": "not-a-date",
        "rider_id": "R6", "helmet_detected": True, "confidence": 0.5,
    })
    assert r.status_code == 400


def test_confidence_out_of_range_rejected(client):
    r = post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T12:00:00Z",
        "rider_id": "R6", "helmet_detected": True, "confidence": 1.5,
    })
    assert r.status_code == 400


def test_wrong_type_rejected(client):
    r = post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T12:00:00Z",
        "rider_id": "R6", "helmet_detected": "yes", "confidence": 0.5,
    })
    assert r.status_code == 400


def test_new_decision_transition(client):
    r = post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T13:00:00Z",
        "rider_id": "R7", "helmet_detected": True, "confidence": 0.9,
    })
    assert r.get_json()["state_transition"] == "new_decision"


def test_reaffirmed_transition_when_winner_unchanged(client):
    ts = "2026-01-01T13:05:00Z"
    post_event(client, {"camera_id": "CAM01", "timestamp": ts, "rider_id": "R8", "helmet_detected": True, "confidence": 0.9})
    r = post_event(client, {"camera_id": "CAM02", "timestamp": ts, "rider_id": "R8", "helmet_detected": True, "confidence": 0.4})
    assert r.get_json()["state_transition"] == "decision_reaffirmed"


def test_missing_rider_state_returns_404(client):
    r = client.get("/state/UNKNOWN_RIDER")
    assert r.status_code == 404


def test_gap_between_events_does_not_break_state(client):
    """Simulates camera downtime: a large time gap between two events for the
    same rider. The system should not crash or fabricate intermediate state."""
    post_event(client, {"camera_id": "CAM01", "timestamp": "2026-01-01T13:00:00Z", "rider_id": "R9", "helmet_detected": True, "confidence": 0.9})
    post_event(client, {"camera_id": "CAM01", "timestamp": "2026-01-01T13:20:00Z", "rider_id": "R9", "helmet_detected": False, "confidence": 0.9})

    decisions = client.get("/decisions/R9").get_json()
    assert len(decisions) == 2
    assert decisions[0]["compliance"] is True
    assert decisions[1]["compliance"] is False


def test_rider_seen_only_once_has_no_further_evidence(client):
    post_event(client, {"camera_id": "CAM05", "timestamp": "2026-01-01T13:02:00Z", "rider_id": "R10", "helmet_detected": True, "confidence": 0.85})
    state = client.get("/state/R10").get_json()
    assert state["last_seen"] == "2026-01-01T13:02:00Z"
    assert len(state["evidence"]) == 1
