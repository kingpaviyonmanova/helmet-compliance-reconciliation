"""Append-only, JSON-lines audit trail.

Every ingested event (accepted, duplicate, or rejected) and every resulting
decision is recorded with enough detail to fully reconstruct why the system
made the decision it did.
"""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import Decision, Event


class AuditLogger:
    def __init__(self, log_path: str = "logs/audit.log"):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def log_event(
        self,
        event: Event,
        is_duplicate: bool,
        decision: Optional[Decision],
        transition: str,
        sequence: int,
    ) -> None:
        record = {
            "sequence": sequence,
            "type": "event",
            "logged_at": self._now(),
            "input": {
                "camera_id": event.camera_id,
                "timestamp": event.timestamp,
                "rider_id": event.rider_id,
                "helmet_detected": event.helmet_detected,
                "confidence": event.confidence,
            },
            "is_duplicate": is_duplicate,
            "state_transition": transition,
            "resulting_decision": decision.to_dict() if decision else None,
        }
        self._write(record)

    def log_rejected(self, raw_payload, error: str, sequence: int) -> None:
        record = {
            "sequence": sequence,
            "type": "event_rejected",
            "logged_at": self._now(),
            "input": raw_payload,
            "error": error,
        }
        self._write(record)

    def log_decision(self, decision: Decision, sequence: int) -> None:
        record = {
            "sequence": sequence,
            "type": "decision",
            "logged_at": self._now(),
            "output": decision.to_dict(),
        }
        self._write(record)

    def _write(self, record: dict) -> None:
        with self._lock:
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, sort_keys=True) + "\n")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    def clear(self) -> None:
        with self._lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            if self.log_path.exists():
                self.log_path.unlink()
            self.log_path.touch()

    def read_all(self) -> list:
        if not self.log_path.exists():
            return []
        with self.log_path.open("r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
