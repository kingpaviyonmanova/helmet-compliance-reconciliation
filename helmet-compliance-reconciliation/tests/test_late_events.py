def post_event(client, event):
    return client.post("/events", json=event)


def test_late_event_creates_retroactive_decision(client):
    post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T10:00:10Z",
        "rider_id": "R1", "helmet_detected": True, "confidence": 0.9,
    })

    r_late = post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T10:00:00Z",
        "rider_id": "R1", "helmet_detected": False, "confidence": 0.85,
    })
    assert r_late.get_json()["state_transition"] == "late_arrival_new_decision"

    decisions = client.get("/decisions/R1").get_json()
    timestamps = [d["timestamp"] for d in decisions]
    assert timestamps == sorted(timestamps)
    assert len(decisions) == 2


def test_late_event_does_not_change_the_current_latest_state(client):
    post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T10:00:10Z",
        "rider_id": "R1", "helmet_detected": True, "confidence": 0.9,
    })
    post_event(client, {
        "camera_id": "CAM01", "timestamp": "2026-01-01T10:00:00Z",
        "rider_id": "R1", "helmet_detected": False, "confidence": 0.85,
    })

    latest_state = client.get("/state/R1").get_json()
    assert latest_state["last_seen"] == "2026-01-01T10:00:10Z"
    assert latest_state["compliance"] is True


def test_late_event_can_revise_an_existing_decision(client):
    ts = "2026-01-01T10:05:00Z"
    post_event(client, {
        "camera_id": "CAM02", "timestamp": ts,
        "rider_id": "R2", "helmet_detected": False, "confidence": 0.5,
    })
    r2 = post_event(client, {
        "camera_id": "CAM01", "timestamp": ts,
        "rider_id": "R2", "helmet_detected": True, "confidence": 0.95,
    })
    assert r2.get_json()["state_transition"] == "decision_revised"
    assert r2.get_json()["decision"]["compliance"] is True
