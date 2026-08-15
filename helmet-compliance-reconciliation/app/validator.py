"""Validation and normalization for incoming event payloads."""
from datetime import datetime, timezone

REQUIRED_FIELDS = ["camera_id", "timestamp", "rider_id", "helmet_detected", "confidence"]


class ValidationError(Exception):
    """Raised when an incoming event payload fails validation."""


def normalize_timestamp(ts: str) -> str:
    """Parse an ISO 8601 timestamp (with or without an explicit offset) and
    normalize it to a canonical UTC ISO 8601 string ending in 'Z'.

    Normalizing timestamps is what lets events reported in different time
    zones by different cameras be compared and ordered consistently.
    """
    if not isinstance(ts, str) or not ts.strip():
        raise ValidationError("timestamp must be a non-empty string")

    s = ts.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"

    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        raise ValidationError(f"invalid timestamp format: {ts!r}")

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)

    if dt.microsecond:
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_event(payload: dict) -> dict:
    """Validate a raw JSON payload and return a normalized dict of fields.

    Raises ValidationError with a descriptive message on any problem.
    """
    if not isinstance(payload, dict):
        raise ValidationError("payload must be a JSON object")

    missing = [f for f in REQUIRED_FIELDS if f not in payload]
    if missing:
        raise ValidationError(f"missing required fields: {missing}")

    camera_id = payload["camera_id"]
    rider_id = payload["rider_id"]
    helmet_detected = payload["helmet_detected"]
    confidence = payload["confidence"]
    timestamp = payload["timestamp"]

    if not isinstance(camera_id, str) or not camera_id.strip():
        raise ValidationError("camera_id must be a non-empty string")
    if not isinstance(rider_id, str) or not rider_id.strip():
        raise ValidationError("rider_id must be a non-empty string")
    if not isinstance(helmet_detected, bool):
        raise ValidationError("helmet_detected must be a boolean")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ValidationError("confidence must be a float")

    confidence = float(confidence)
    if not (0.0 <= confidence <= 1.0):
        raise ValidationError("confidence must be between 0.0 and 1.0")

    norm_ts = normalize_timestamp(timestamp)

    return {
        "camera_id": camera_id.strip(),
        "timestamp": norm_ts,
        "rider_id": rider_id.strip(),
        "helmet_detected": helmet_detected,
        "confidence": confidence,
    }
