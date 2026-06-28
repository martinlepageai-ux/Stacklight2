#!/usr/bin/env python3
"""Authoritative Blackboard Governance v1 contract verifier (ported from
`if_blackboard_governance_contracts.py`).

This is the single authoritative contract verifier for the app. It proves JSON
shape and deterministic hash bindings for event envelopes and proof packets
against the v1 schemas; it does not prove a deployed signing service, database
RLS, or SaaS runtime.

Schema paths are adapted to live next to the backend in `governance_schemas/`.
All canonicalization, hashing and contract logic is preserved verbatim so the
backend cannot drift into a looser parallel contract.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator
except Exception as exc:  # pragma: no cover - exercised only on missing dep
    Draft202012Validator = None  # type: ignore[assignment]
    JSONSCHEMA_IMPORT_ERROR = exc
else:
    JSONSCHEMA_IMPORT_ERROR = None


BASE = Path(__file__).resolve().parent
SCHEMA_DIR = BASE / "governance_schemas"
EVENT_SCHEMA_PATH = SCHEMA_DIR / "event-envelope.schema.v1.json"
PACKET_SCHEMA_PATH = SCHEMA_DIR / "proof-packet.schema.v1.json"

REQUIRED_EVENT_TYPES = {
    "task.created",
    "task.updated",
    "task.closed",
    "session.bound",
    "checkpoint.written",
    "evidence.attached",
    "evidence.sanitized",
    "signal.raised",
    "access.logged",
    "redaction.applied",
    "risk.evaluated",
    "claim_boundary.evaluated",
    "approval.requested",
    "approval.decided",
    "review.assigned",
    "review.completed",
    "governance.asset.registered",
    "governance.asset.updated",
    "regulatory.posture.updated",
    "vendor.assessed",
    "incident.logged",
    "incident.updated",
    "proof_packet.requested",
    "proof_packet.assembled",
    "proof_packet.exported",
    "auth.decision_recorded",
    "lifecycle.applied",
}

_SCHEMA_CACHE: dict[str, dict[str, Any]] = {}


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sha256_hex(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def sha256_uri(value: Any) -> str:
    return f"sha256:{sha256_hex(value)}"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path | None, payload: Any) -> None:
    text = json.dumps(payload, indent=2, sort_keys=False, ensure_ascii=True) + "\n"
    if path:
        path.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def load_schema(kind: str) -> dict[str, Any]:
    if kind in _SCHEMA_CACHE:
        return _SCHEMA_CACHE[kind]
    path = EVENT_SCHEMA_PATH if kind == "event" else PACKET_SCHEMA_PATH
    schema = load_json(path)
    if Draft202012Validator is None:
        raise RuntimeError(f"jsonschema import failed: {JSONSCHEMA_IMPORT_ERROR}")
    Draft202012Validator.check_schema(schema)
    _SCHEMA_CACHE[kind] = schema
    return schema


def schema_errors(kind: str, payload: dict[str, Any]) -> list[str]:
    schema = load_schema(kind)
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
    return [f"{'.'.join(str(p) for p in err.path) or '$'}: {err.message}" for err in errors]


def event_hash_material(event: dict[str, Any]) -> dict[str, Any]:
    material = copy.deepcopy(event)
    material.pop("event_hash", None)
    material.pop("integrity", None)
    return material


def expected_event_hash(event: dict[str, Any]) -> str:
    return sha256_uri(event_hash_material(event))


def expected_payload_hash(event: dict[str, Any]) -> str:
    return sha256_uri(event.get("payload", {}))


def redaction_manifest_hash_material(manifest: dict[str, Any]) -> dict[str, Any]:
    material = copy.deepcopy(manifest)
    material.pop("manifest_sha256", None)
    return material


def expected_redaction_manifest_hash(packet: dict[str, Any]) -> str:
    return sha256_uri(redaction_manifest_hash_material(packet.get("redaction_manifest", {})))


def packet_hash_material(packet: dict[str, Any]) -> dict[str, Any]:
    material = copy.deepcopy(packet)
    material.pop("integrity", None)
    return material


def expected_packet_hash(packet: dict[str, Any]) -> str:
    return sha256_uri(packet_hash_material(packet))


def contract_errors_event(event: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    integrity = event.get("integrity") if isinstance(event.get("integrity"), dict) else {}
    attestation = event.get("transport_attestation") if isinstance(event.get("transport_attestation"), dict) else {}
    origin_class = attestation.get("origin_class")
    public_transport_origins = {
        "https_api": {"managed_edge"},
        "mcp_gateway": {"managed_mcp_gateway"},
        "websocket_live": {"managed_websocket_gateway"},
    }
    operator_origins = {
        "operator_ssh",
        "operator_stdio_mcp",
        "operator_http_mcp",
        "remote_ssh",
        "cloudflare_tunnel",
        "maintenance_bridge",
        "unknown",
    }
    if event.get("event_hash") != expected_event_hash(event):
        errors.append("event_hash does not match canonical event material")
    if integrity.get("payload_sha256") != expected_payload_hash(event):
        errors.append("integrity.payload_sha256 does not match canonical payload")
    if integrity.get("integrity_class") in {"signed", "signed_and_receipted"} and "signature" not in integrity:
        errors.append("signed integrity class requires signature")
    if integrity.get("integrity_class") == "signed_and_receipted" and not integrity.get("receipt_id"):
        errors.append("signed_and_receipted integrity class requires receipt_id")
    if event.get("transport_class") == "operator_break_glass" and event.get("source_harness") != "operator_admin":
        errors.append("operator_break_glass transport requires source_harness=operator_admin")
    if event.get("transport_class") in public_transport_origins and origin_class not in public_transport_origins[event["transport_class"]]:
        errors.append("public transport_class requires matching managed transport_attestation.origin_class")
    if origin_class in operator_origins and event.get("transport_class") != "operator_break_glass":
        errors.append("operator or tunnel origin_class requires transport_class=operator_break_glass")
    return errors


def contract_errors_packet(packet: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    integrity = packet.get("integrity") if isinstance(packet.get("integrity"), dict) else {}
    if integrity.get("packet_sha256") != expected_packet_hash(packet):
        errors.append("integrity.packet_sha256 does not match canonical packet material")
    expected_manifest = expected_redaction_manifest_hash(packet)
    manifest = packet.get("redaction_manifest") if isinstance(packet.get("redaction_manifest"), dict) else {}
    if manifest.get("manifest_sha256") != expected_manifest:
        errors.append("redaction_manifest.manifest_sha256 does not match canonical redaction manifest")
    if integrity.get("manifest_sha256") and integrity.get("manifest_sha256") != manifest.get("manifest_sha256"):
        errors.append("integrity.manifest_sha256 does not match redaction_manifest.manifest_sha256")
    if integrity.get("integrity_class") in {"signed", "signed_and_receipted"} and "signature" not in integrity:
        errors.append("signed integrity class requires signature")
    if integrity.get("integrity_class") == "signed_and_receipted":
        if not integrity.get("receipt_id"):
            errors.append("signed_and_receipted integrity class requires integrity.receipt_id")
        if packet.get("receipt_id") and integrity.get("receipt_id") != packet.get("receipt_id"):
            errors.append("integrity.receipt_id must match packet.receipt_id when both are present")
    non_claims = packet.get("non_claims") if isinstance(packet.get("non_claims"), list) else []
    if not any("semantic correctness" in str(item).lower() for item in non_claims):
        errors.append("non_claims must include semantic correctness boundary")
    return errors


def validate_payload(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    errors = schema_errors(kind, payload)
    errors.extend(contract_errors_event(payload) if kind == "event" else contract_errors_packet(payload))
    return {
        "ok": not errors,
        "kind": kind,
        "errors": errors,
    }


def sample_evidence(now: str) -> dict[str, Any]:
    artifact_body = {"demo": "artifact", "timestamp": now}
    return {
        "artifact_id": "art_demo",
        "uri": "s3://demo/artifact.txt",
        "evidence_type": "artifact",
        "sha256": sha256_hex(artifact_body),
        "confidence": "verified",
        "redaction": "none",
        "content_trust": "sanitized_projection",
        "captured_at": now,
        "source": "demo",
    }


def sample_event() -> dict[str, Any]:
    now = "2026-06-27T22:00:00Z"
    event: dict[str, Any] = {
        "schema_version": "if.blackboard.governance_event.v1",
        "event_id": "evt_demo_001",
        "tenant_id": "ten_demo",
        "workspace_id": "ws_demo",
        "project_id": "proj_demo",
        "task_id": "task_demo",
        "session_id": "sess_demo",
        "agent_id": "agent_demo",
        "principal_id": "user_demo",
        "event_type": "checkpoint.written",
        "source_harness": "rook",
        "transport_class": "https_api",
        "transport_attestation": {
            "origin_class": "managed_edge",
            "attested_by": "transport_attestation_demo",
            "observed_at": now,
            "client_ip_hash": sha256_hex({"ip": "198.51.100.10"}),
            "user_agent_hash": sha256_hex({"ua": "blackboard-cli/demo"}),
            "client_app": "blackboard-cli",
        },
        "payload": {"summary": "demo checkpoint"},
        "evidence_refs": [sample_evidence(now)],
        "policy_hash": sha256_uri({"policy": "demo"}),
        "redaction_policy_id": "redact_v1",
        "idempotency_key": "idem-demo-0000001",
        "prev_hash": None,
        "event_hash": "sha256:placeholder",
        "integrity": {
            "integrity_class": "signed",
            "payload_sha256": "sha256:placeholder",
            "canonicalization": "json-c14n-v1",
            "key_id": "kid_demo",
            "signature": {
                "alg": "ed25519",
                "value": "base64signaturevalue",
            },
        },
        "created_at": now,
    }
    event["integrity"]["payload_sha256"] = expected_payload_hash(event)
    event["event_hash"] = expected_event_hash(event)
    return event


def sample_packet() -> dict[str, Any]:
    now = "2026-06-27T22:00:00Z"
    evidence = sample_evidence(now)
    packet: dict[str, Any] = {
        "schema_version": "if.blackboard.proof_packet.v1",
        "packet_id": "pp_demo",
        "tenant_id": "ten_demo",
        "workspace_id": "ws_demo",
        "project_id": "proj_demo",
        "task_ids": ["task_demo"],
        "session_ids": ["sess_demo"],
        "event_range": {
            "first_event_id": "evt_demo_001",
            "last_event_id": "evt_demo_009",
            "event_count": 9,
        },
        "hash_chain_root": sha256_uri({"events": ["evt_demo_001", "evt_demo_009"]}),
        "evidence_refs": [evidence],
        "claim_boundary": {
            "decision_id": "cb_demo",
            "engine_version": "1.0.0",
            "evaluated_at": now,
            "summary": {
                "verified": 1,
                "claimed": 0,
                "inferred": 0,
                "stale": 0,
                "missing": 0,
                "blocked": 1,
                "not_claimed": 1,
            },
            "blocked_claims": [
                {
                    "claim": "work was semantically correct",
                    "reason": "requires human review or domain verifier",
                }
            ],
        },
        "redaction_manifest": {
            "manifest_id": "redact_manifest_demo",
            "policy_id": "redact_v1",
            "manifest_sha256": "sha256:placeholder",
            "applied_at": now,
            "summary": {
                "none": 1,
                "partial": 0,
                "removed": 0,
            },
        },
        "access_log_ids": ["access_demo"],
        "non_claims": [
            "Receipt proves artifact bytes and integrity, not semantic correctness."
        ],
        "receipt_id": "rcpt_demo",
        "integrity": {
            "packet_sha256": "sha256:placeholder",
            "manifest_sha256": "sha256:placeholder",
            "canonicalization": "json-c14n-v1",
            "key_id": "kid_demo",
            "integrity_class": "signed_and_receipted",
            "signature": {
                "alg": "ed25519",
                "value": "base64signaturevalue",
            },
            "receipt_id": "rcpt_demo",
        },
        "assembled_at": now,
        "packet_status": "exported",
    }
    packet["redaction_manifest"]["manifest_sha256"] = expected_redaction_manifest_hash(packet)
    packet["integrity"]["manifest_sha256"] = packet["redaction_manifest"]["manifest_sha256"]
    packet["integrity"]["packet_sha256"] = expected_packet_hash(packet)
    return packet


def run_smoke() -> dict[str, Any]:
    """Built-in positive and negative contract checks (importable for the API)."""
    event = sample_event()
    packet = sample_packet()
    checks: list[dict[str, Any]] = []
    for kind, payload in (("event", event), ("packet", packet)):
        result = validate_payload(kind, payload)
        checks.append({"name": f"{kind}_positive", "ok": result["ok"], "errors": result["errors"]})

    bad_event = copy.deepcopy(event)
    bad_event["integrity"].pop("signature", None)
    result = validate_payload("event", bad_event)
    checks.append({"name": "event_missing_signature_negative", "ok": not result["ok"], "errors": result["errors"]})

    tunnel_event = copy.deepcopy(event)
    tunnel_event["transport_attestation"]["origin_class"] = "maintenance_bridge"
    tunnel_event["event_hash"] = expected_event_hash(tunnel_event)
    result = validate_payload("event", tunnel_event)
    checks.append({"name": "event_operator_origin_claimed_as_https_negative", "ok": not result["ok"], "errors": result["errors"]})

    bad_packet = copy.deepcopy(packet)
    bad_packet.pop("non_claims", None)
    result = validate_payload("packet", bad_packet)
    checks.append({"name": "packet_missing_non_claims_negative", "ok": not result["ok"], "errors": result["errors"]})

    ok = all(item["ok"] for item in checks)
    return {"ok": ok, "checks": checks}


def cmd_sample(args: argparse.Namespace) -> int:
    payload = sample_event() if args.kind == "event" else sample_packet()
    write_json(Path(args.out) if args.out else None, payload)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    payload = load_json(Path(args.path))
    if not isinstance(payload, dict):
        print(json.dumps({"ok": False, "errors": ["payload must be a JSON object"]}, indent=2))
        return 2
    result = validate_payload(args.kind, payload)
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0 if result["ok"] else 2


def cmd_smoke(_args: argparse.Namespace) -> int:
    result = run_smoke()
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0 if result["ok"] else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sample = sub.add_parser("sample", help="Emit a representative contract payload")
    sample.add_argument("kind", choices=["event", "packet"])
    sample.add_argument("--out", default="", help="Write sample payload to this path instead of stdout")
    sample.set_defaults(func=cmd_sample)

    validate = sub.add_parser("validate", help="Validate a payload against schema and deterministic bindings")
    validate.add_argument("kind", choices=["event", "packet"])
    validate.add_argument("path", help="JSON payload path")
    validate.set_defaults(func=cmd_validate)

    smoke = sub.add_parser("smoke", help="Run built-in positive and negative contract checks")
    smoke.set_defaults(func=cmd_smoke)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
