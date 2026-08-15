"""Flask API for the real-time helmet compliance reconciliation system.

Endpoints:
    POST /events                    ingest one detection event
    GET  /decisions/<rider_id>      all decisions for a rider, chronological
    GET  /decisions/<rider_id>/latest  latest reconciled state for a rider
    GET  /state/<rider_id>          alias of the above
    GET  /riders                    all known rider ids
    GET  /health                    liveness check
    POST /reset                     clear in-memory state (testing/replay)
"""
import itertools

from flask import Flask, jsonify, request

from .audit import AuditLogger
from .models import Event
from .state_manager import StateManager
from .validator import ValidationError, validate_event

app = Flask(__name__)

state_manager = StateManager()
audit_logger = AuditLogger()
_sequence_counter = itertools.count(1)


@app.route("/events", methods=["POST"])
def post_event():
    raw_payload = request.get_json(silent=True)
    seq = next(_sequence_counter)

    if raw_payload is None:
        audit_logger.log_rejected(
            request.data.decode("utf-8", errors="replace"), "invalid or missing JSON body", seq
        )
        return jsonify({"error": "invalid or missing JSON body"}), 400

    try:
        normalized = validate_event(raw_payload)
    except ValidationError as e:
        audit_logger.log_rejected(raw_payload, str(e), seq)
        return jsonify({"error": str(e)}), 400

    event = Event(**normalized)
    is_duplicate, decision, transition = state_manager.ingest(event)
    audit_logger.log_event(event, is_duplicate, decision, transition, seq)

    if decision is not None and not is_duplicate:
        audit_logger.log_decision(decision, next(_sequence_counter))

    response = {
        "status": "duplicate_ignored" if is_duplicate else "accepted",
        "state_transition": transition,
        "decision": decision.to_dict() if decision else None,
    }
    return jsonify(response), 200


@app.route("/decisions/<rider_id>", methods=["GET"])
def get_decisions(rider_id):
    decisions = state_manager.get_all_decisions(rider_id)
    return jsonify([d.to_dict() for d in decisions]), 200


@app.route("/decisions/<rider_id>/latest", methods=["GET"])
def get_latest_decision(rider_id):
    state = state_manager.get_rider_state(rider_id)
    if state is None:
        return jsonify({"error": "no state found for rider"}), 404
    return jsonify(state.to_dict()), 200


@app.route("/state/<rider_id>", methods=["GET"])
def get_state(rider_id):
    state = state_manager.get_rider_state(rider_id)
    if state is None:
        return jsonify({"error": "no state found for rider"}), 404
    return jsonify(state.to_dict()), 200


@app.route("/riders", methods=["GET"])
def list_riders():
    return jsonify(state_manager.all_rider_ids()), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/reset", methods=["POST"])
def reset():
    """Clears in-memory rider state. Does not touch the audit log, so the
    audit trail remains a complete, append-only history across replays."""
    state_manager.reset()
    return jsonify({"status": "reset"}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
