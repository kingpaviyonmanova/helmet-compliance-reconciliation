"""Versioned, time-ordered per-rider state reconstruction.

Handles out-of-order arrival, duplicate suppression, and retroactive
recomputation of decisions when late events arrive.
"""
import threading
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from .models import Decision, Event, RiderState
from .reconciler import reconcile


class StateManager:
    """In-memory, thread-safe store of rider state.

    Data layout:
      _buckets[rider_id][timestamp] -> {dedup_key: Event}
          all distinct events seen for that rider at that timestamp
      _decisions[rider_id][timestamp] -> Decision
          the current reconciled decision for that timestamp, recomputed
          whenever its bucket changes

    Memory is bounded per rider via `max_timestamps_per_rider`: once a rider
    accumulates more distinct timestamps than the bound, the oldest are
    evicted (both from the event buckets and the decision cache).
    """

    def __init__(self, max_timestamps_per_rider: int = 10000):
        self._lock = threading.RLock()
        self._buckets: Dict[str, Dict[str, Dict[tuple, Event]]] = defaultdict(lambda: defaultdict(dict))
        self._decisions: Dict[str, Dict[str, Decision]] = defaultdict(dict)
        self._max_timestamps_per_rider = max_timestamps_per_rider

    def ingest(self, event: Event) -> Tuple[bool, Optional[Decision], str]:
        """Ingest one validated Event.

        Returns:
            is_duplicate: True if this exact event was already recorded
            decision: the (possibly recomputed) Decision for this timestamp
            transition: a short label describing what happened to the state
                        ("new_decision", "late_arrival_new_decision",
                         "decision_revised", "decision_reaffirmed",
                         "duplicate_ignored")
        """
        with self._lock:
            rider_bucket = self._buckets[event.rider_id]
            ts_bucket = rider_bucket[event.timestamp]
            key = event.dedup_key()

            if key in ts_bucket:
                existing_decision = self._decisions[event.rider_id].get(event.timestamp)
                return True, existing_decision, "duplicate_ignored"

            is_late = self._is_late(event)

            ts_bucket[key] = event
            self._enforce_bounds(event.rider_id)

            events_at_ts = list(ts_bucket.values())
            decision = reconcile(event.rider_id, event.timestamp, events_at_ts)
            prev_decision = self._decisions[event.rider_id].get(event.timestamp)
            self._decisions[event.rider_id][event.timestamp] = decision

            if prev_decision is None:
                transition = "late_arrival_new_decision" if is_late else "new_decision"
            elif prev_decision.compliance != decision.compliance:
                transition = "decision_revised"
            else:
                transition = "decision_reaffirmed"

            return False, decision, transition

    def _is_late(self, event: Event) -> bool:
        """An event is 'late' if a newer timestamp has already been recorded
        for this rider by the time it arrives."""
        rider_bucket = self._buckets[event.rider_id]
        existing_timestamps = list(rider_bucket.keys())
        if not existing_timestamps:
            return False
        return event.timestamp < max(existing_timestamps)

    def _enforce_bounds(self, rider_id: str) -> None:
        rider_bucket = self._buckets[rider_id]
        overflow = len(rider_bucket) - self._max_timestamps_per_rider
        if overflow > 0:
            oldest = sorted(rider_bucket.keys())[:overflow]
            for ts in oldest:
                del rider_bucket[ts]
                self._decisions[rider_id].pop(ts, None)

    def get_rider_state(self, rider_id: str) -> Optional[RiderState]:
        """Latest (most recent timestamp) reconciled state for a rider."""
        with self._lock:
            decisions = self._decisions.get(rider_id)
            if not decisions:
                return None
            latest_ts = max(decisions.keys())
            latest = decisions[latest_ts]
            agg_confidence = (
                sum(e.confidence for e in latest.evidence) / len(latest.evidence)
                if latest.evidence
                else None
            )
            return RiderState(
                rider_id=rider_id,
                last_seen=latest_ts,
                compliance=latest.compliance,
                confidence=agg_confidence,
                evidence=latest.evidence,
            )

    def get_decision(self, rider_id: str, timestamp: str) -> Optional[Decision]:
        with self._lock:
            return self._decisions.get(rider_id, {}).get(timestamp)

    def get_all_decisions(self, rider_id: str) -> List[Decision]:
        """All decisions for a rider, in chronological (timestamp) order."""
        with self._lock:
            decisions = self._decisions.get(rider_id, {})
            return [decisions[ts] for ts in sorted(decisions.keys())]

    def all_rider_ids(self) -> List[str]:
        with self._lock:
            return sorted(self._buckets.keys())

    def reset(self) -> None:
        """Clear all in-memory state. Used between replay runs and in tests."""
        with self._lock:
            self._buckets.clear()
            self._decisions.clear()
