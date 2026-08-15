# Real-Time Helmet Compliance Reconciliation System

A local system that ingests asynchronous, potentially out-of-order and
duplicated helmet-detection events from multiple traffic cameras, reconstructs
each rider's compliance state over time, deterministically resolves conflicts
between overlapping cameras, and produces a fully auditable, replayable
decision log.

## How it works

- **Ingestion** (`app/validator.py`): every event POSTed to `/events` is
  validated (required fields, types, confidence range, ISO 8601 timestamp)
  and its timestamp is normalized to UTC so events from different offsets
  compare correctly.
- **State reconstruction** (`app/state_manager.py`): events are bucketed per
  `(rider_id, timestamp)`. Exact duplicates (same camera, rider, timestamp,
  helmet_detected, confidence) are detected and ignored. Events with an
  earlier timestamp than the rider's current latest event are treated as
  *late* and trigger a retroactive recompute of that timestamp's decision.
- **Conflict resolution** (`app/reconciler.py`): when more than one camera
  reports for the same rider at the same timestamp, the event with the
  highest `confidence` wins; ties are broken deterministically by the lower
  `camera_id` (string comparison). Because the winner depends only on the
  *set* of events at that timestamp (not arrival order), replaying the same
  events in any order produces the same decision.
- **Audit trail** (`app/audit.py`): every accepted event, rejected event, and
  resulting decision is appended as one JSON line to `logs/audit.log`,
  including the input, the state transition (`new_decision`,
  `late_arrival_new_decision`, `decision_revised`, `decision_reaffirmed`,
  `duplicate_ignored`), and the resulting decision -- giving full
  traceability from any decision back to the evidence that produced it.
- **Replay & idempotency**: `POST /reset` clears in-memory rider state (the
  audit log is untouched). `scripts/replay.py` runs the same event stream
  through the API twice and diffs the resulting decisions to prove
  determinism.

## Project layout

```
helmet-compliance-reconciliation/
├── app/
│   ├── main.py            Flask API (routes)
│   ├── models.py           Event / Decision / RiderState dataclasses
│   ├── validator.py        Event validation & timestamp normalization
│   ├── reconciler.py       Deterministic conflict resolution
│   ├── state_manager.py    Versioned, time-ordered per-rider state
│   └── audit.py            Append-only JSON-lines audit log
├── fixtures/                Sample event streams covering edge cases
├── tests/                   Automated test suite (pytest)
├── scripts/
│   ├── simulate_camera.py  Replays a fixture file against the API
│   └── replay.py            Verifies replay determinism/idempotency
├── logs/
│   └── audit.log            Generated at runtime
├── requirements.txt
└── README.md
```

## Setup

Requires Python 3.9+.

```bash
git clone <this-repo-url>
cd helmet-compliance-reconciliation
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run the API

```bash
python -m app.main
# Flask listens on http://localhost:5000
```

Send a test event:

```bash
curl -X POST http://localhost:5000/events \
  -H "Content-Type: application/json" \
  -d '{"camera_id":"CAM01","timestamp":"2026-01-01T09:00:00Z","rider_id":"R100","helmet_detected":true,"confidence":0.95}'
```

Endpoints:

| Method | Path                        | Purpose                                   |
|--------|-----------------------------|--------------------------------------------|
| POST   | `/events`                   | Ingest one detection event                |
| GET    | `/decisions/<rider_id>`     | All decisions for a rider (chronological)  |
| GET    | `/state/<rider_id>`         | Latest reconciled state for a rider        |
| GET    | `/riders`                   | All known rider ids                        |
| POST   | `/reset`                    | Clear in-memory state (testing/replay)     |
| GET    | `/health`                   | Liveness check                             |

## Simulate camera feeds from fixtures

With the API running in one terminal, in another:

```bash
python scripts/simulate_camera.py fixtures/mixed_events.json
python scripts/simulate_camera.py fixtures/late_events.json --shuffle --delay 0.05
```

## Verify replay determinism & idempotency

```bash
python scripts/replay.py fixtures/mixed_events.json
python scripts/replay.py fixtures/*.json --also-duplicate
```

This resets state, replays the stream twice, and fails (exit code 1) if the
two runs produce different decisions. Final decisions are written to
`logs/replay_result.json`.

## Fixtures (edge cases)

All in `fixtures/`:

- `normal_events.json` — in-order, non-conflicting baseline.
- `duplicate_events.json` — exact repeats, including one with a differently
  formatted (but equivalent) timestamp, to prove normalization-aware dedup.
- `late_events.json` — events arriving out of chronological order,
  triggering retroactive decisions.
- `conflicting_events.json` — cameras disagreeing on the same rider/timestamp,
  including a confidence tie to exercise the camera_id tie-breaker.
- `missing_events.json` — sparse data simulating camera downtime/gaps.
- `mixed_events.json` — duplicates, late arrivals, conflicts, and gaps
  combined across multiple riders.

## Run the test suite

```bash
pytest
```

The suite (`tests/`) covers: duplicate events, late events, conflict
resolution (including tie-breaking and order-independence), state
transitions, missing/gapped data, validation errors, and end-to-end replay
consistency/idempotency via the Flask test client.

## Audit log

Every event and decision is appended to `logs/audit.log` as one JSON object
per line. Example record:

```json
{"sequence": 3, "type": "event", "logged_at": "...", "input": {...}, "is_duplicate": false, "state_transition": "decision_revised", "resulting_decision": {...}}
```

Delete `logs/audit.log` (or call `AuditLogger.clear()`) to start a fresh
audit trail; it is otherwise append-only.

## Constraints honored

Pure Python + Flask, no ML models, no external services (camera feeds are
simulated from local fixture files), no databases (audit trail is a local
append-only log file), single-process/local execution only.
