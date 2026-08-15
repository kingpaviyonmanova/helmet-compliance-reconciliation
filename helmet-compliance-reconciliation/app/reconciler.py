"""Deterministic conflict resolution between overlapping camera reports."""
from typing import List

from .models import Decision, Event, Evidence


def reconcile(rider_id: str, timestamp: str, events: List[Event]) -> Decision:
    """Resolve all events for one (rider_id, timestamp) bucket into a single
    Decision.

    Reconciliation rule (applied in order, both fully deterministic):
      1. Prefer the event with the highest confidence.
      2. If confidence is tied, prefer the camera with the lexicographically
         lower camera_id.

    Because the winner is chosen by sorting on (confidence, camera_id) alone,
    the result never depends on arrival order -- replaying the same set of
    events in any order produces the same winner every time.
    """
    if not events:
        raise ValueError("cannot reconcile an empty event list")

    ordered = sorted(events, key=lambda e: (-e.confidence, e.camera_id))
    winner = ordered[0]

    disagreeing = [e for e in events if e.helmet_detected != winner.helmet_detected]

    if not disagreeing:
        reason = (
            f"Consistent evidence from {len(events)} camera(s); "
            f"winning report from {winner.camera_id} (confidence={winner.confidence:.3f})"
        )
    else:
        reason = (
            f"Conflict resolved: {winner.camera_id} won with confidence="
            f"{winner.confidence:.3f} (helmet_detected={winner.helmet_detected}) "
            f"over {len(disagreeing)} disagreeing camera(s); "
            f"tie-break rule=confidence-desc-then-camera_id-asc"
        )

    evidence = [
        Evidence(camera_id=e.camera_id, helmet_detected=e.helmet_detected, confidence=e.confidence)
        for e in sorted(events, key=lambda e: e.camera_id)
    ]

    return Decision(
        rider_id=rider_id,
        timestamp=timestamp,
        compliance=winner.helmet_detected,
        reason=reason,
        evidence=evidence,
    )
