"""Core data structures shared across the reconciliation system."""
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class Event:
    """A single normalized detection event from a camera."""
    camera_id: str
    timestamp: str  # normalized ISO 8601 UTC string, e.g. 2026-01-01T10:00:00Z
    rider_id: str
    helmet_detected: bool
    confidence: float

    def dedup_key(self) -> Tuple[str, str, str, bool, float]:
        """Identity used to detect exact-duplicate events (idempotency)."""
        return (
            self.camera_id,
            self.rider_id,
            self.timestamp,
            self.helmet_detected,
            round(self.confidence, 6),
        )


@dataclass
class Evidence:
    """A piece of evidence attached to a Decision (subset of an Event)."""
    camera_id: str
    helmet_detected: bool
    confidence: float

    def to_dict(self) -> dict:
        return {
            "camera_id": self.camera_id,
            "helmet_detected": self.helmet_detected,
            "confidence": self.confidence,
        }


@dataclass
class Decision:
    """A final, deterministic compliance decision for one rider at one timestamp."""
    rider_id: str
    timestamp: str
    compliance: bool
    reason: str
    evidence: List[Evidence] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "rider_id": self.rider_id,
            "timestamp": self.timestamp,
            "compliance": self.compliance,
            "reason": self.reason,
            "evidence": [e.to_dict() for e in self.evidence],
        }


@dataclass
class RiderState:
    """The current (latest-timestamp) reconciled state for a rider."""
    rider_id: str
    last_seen: Optional[str] = None
    compliance: Optional[bool] = None
    confidence: Optional[float] = None
    evidence: List[Evidence] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "rider_id": self.rider_id,
            "last_seen": self.last_seen,
            "compliance": self.compliance,
            "confidence": self.confidence,
            "evidence": [e.to_dict() for e in self.evidence],
        }
