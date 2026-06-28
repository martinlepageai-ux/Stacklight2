"""
if.blackboard — Coordination Evidence Ledger (native Stacklight module).

An append-only ledger for AI-agent task work: task state, session binding,
typed checkpoints, signals, and closeout evidence with SHA-256 result hashing,
plus derived "debt" queues. Inspired by the InfraFabric if.blackboard spec but
implemented natively on MongoDB.

Design notes:
- `bb_events` is the append-only event log (never mutated/deleted).
- `bb_tasks` / `bb_sessions` are projections rebuildable from events; they carry
  pre-computed derived flags + counts so list/queue queries stay cheap.
- Every mutation appends an event AND updates the projection.
"""
import os
import csv
import io
import json
import uuid
import hashlib
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from typing import List, Optional
from pymongo import ReturnDocument

from database import db
from auth import get_current_user, require_role
import governance_contracts as gc

bb_router = APIRouter(prefix="/api/blackboard", tags=["blackboard"])

# ---------------- constants ----------------
TASK_STATUSES = ["open", "in_progress", "blocked", "in_review", "done", "cancelled"]
OPEN_STATUSES = ["open", "in_progress", "blocked", "in_review"]
PRIORITIES = ["low", "medium", "high", "critical"]
CHECKPOINT_TYPES = ["progress", "last_verified", "next_step", "trap", "open_question", "artifact_ref"]
SIGNAL_TYPES = ["blocker", "help", "escalation", "verification", "note"]
ARTIFACT_KINDS = ["file", "url", "commit", "report", "other"]
OUTCOMES = ["success", "partial", "blocked", "abandoned"]
TASK_SEQ_START = 1000

# --- IF-3857 Blackboard Governance contract (canonical) ---
RISK_DIMENSIONS = ["data_sensitivity", "decision_impact", "autonomy", "vendor_maturity", "prohibited_practice"]
# Canonical claim-confidence classes (event-envelope + proof-packet v1).
CLAIM_CLASSES = ["verified", "claimed", "inferred", "stale", "missing", "blocked", "not_claimed"]
# Evidence confidence == canonical claim-confidence classes (no parallel vocabulary).
CONFIDENCE_CLASSES = CLAIM_CLASSES
# Legacy (pre-IF-3857) labels kept only to migrate stored overrides → canonical.
LEGACY_CONFIDENCE_MAP = {
    "replay_verified": "verified",
    "signed_only": "claimed",
    "witnessed": "claimed",
    "operator_recorded": "claimed",
    "inferred": "inferred",
    "not_claimed": "not_claimed",
}
# Product-level claim-boundary buckets shown on the task (distinct from the v1
# claim-boundary engine, which classifies statement confidence).
CLAIM_KEYS = ["verified", "design_partner", "roadmap", "not_claimed"]
EMPTY_CLAIM = {"verified": [], "design_partner": [], "roadmap": [], "not_claimed": []}
PACKET_SCHEMA_VERSION = "if.blackboard.proof_packet.v1"
EVENT_SCHEMA_VERSION = "if.blackboard.governance_event.v1"
HASH_KEY_ID = "kid_hashbound_v1"
REDACTION_STATES = ["none", "partial", "removed"]
DEFAULT_NON_CLAIMS = [
    "Receipt proves artifact bytes and binding metadata, not semantic correctness.",
    "Risk score is a reference calculation, not a production approval decision.",
]
DEFAULT_CLOSEOUT_CLAIMS = [
    {"claim": "Agent completed task", "class": "missing"},
    {"claim": "Work was semantically correct", "class": "not_claimed"},
]


def evaluate_risk(inputs: dict) -> dict:
    """Transparent five-dimension risk score. Reference calculation, not an approval."""
    vals = {d: max(0, min(5, int(inputs.get(d, 0) or 0))) for d in RISK_DIMENSIONS}
    ds, di, au, vm, pp = (vals["data_sensitivity"], vals["decision_impact"], vals["autonomy"],
                          vals["vendor_maturity"], vals["prohibited_practice"])
    raw = ds + di + au + (5 - vm) + pp  # 0..25
    score = round(raw / 25 * 100)
    if pp >= 3:
        tier = "Prohibited"
    elif score >= 75:
        tier = "Critical"
    elif score >= 50:
        tier = "High"
    elif score >= 25:
        tier = "Medium"
    else:
        tier = "Low"
    route = {
        "Low": "Auto-approved",
        "Medium": "Compliance review required",
        "High": "Legal/Security review required",
        "Critical": "Legal/Security review required",
        "Prohibited": "Blocked — prohibited practice",
    }[tier]
    posture = ["EU AI Act", "NIST AI RMF"] if tier in ("Medium", "High", "Critical", "Prohibited") else []
    return {
        "dimensions": vals,
        "risk_score": score,
        "risk_tier": tier,
        "approval_route": route,
        "regulatory_posture": posture,
        "review_required": tier in ("Medium", "High", "Critical", "Prohibited"),
        "evaluated_at": now_iso(),
        "formula_version": "if.blackboard.risk.v1",
    }


def classify_statement(text: str, evidence_ref: str = "", verified: bool = False) -> str:
    """Claim-boundary classifier — semantic correctness is never automatic."""
    t = (text or "").strip().lower()
    if not t:
        return "missing"
    if verified:
        return "verified"
    if any(w in t for w in ["blocked", "cannot", "failed", "pending review", "awaiting"]):
        return "blocked"
    if any(w in t for w in ["stale", "outdated", "out of date", "deprecated"]):
        return "stale"
    if any(w in t for w in ["maybe", "probably", "likely", "assume", "appears", "seems", "i think"]):
        return "inferred"
    if evidence_ref:
        return "claimed"
    return "claimed"


def task_closeout_template(task: dict) -> dict:
    risk = task.get("risk") or {}
    review_required = bool(risk.get("review_required"))
    return {
        "template_id": "task_closeout.v1",
        "required_fields": ["result", "outcome", "evidence_refs_or_non_claims"],
        "evidence_checklist": [
            "At least one evidence reference OR explicit non-claim",
            "Reviewer decision recorded when review is required",
        ],
        "default_claims": DEFAULT_CLOSEOUT_CLAIMS,
        "missing_field_policy": ("Missing claims default to 'missing' or 'not_claimed'; "
                                 "task.closed is blocked until evidence or non-claims are explicit."),
        "review_required": review_required,
        "non_claims": DEFAULT_NON_CLAIMS,
    }


def validate_closeout(task: dict, filled: dict) -> dict:
    """Mechanical closeout gate. Returns blockers, default claims and review trigger."""
    blockers = []
    warnings = []
    risk = task.get("risk") or {}
    review_required = bool(risk.get("review_required"))
    approved = (task.get("approval") or {}).get("decision") == "approved"
    if review_required and not approved:
        blockers.append({"code": "review.required",
                         "message": f"Assign reviewer before closeout for {risk.get('risk_tier', 'Medium')} risk."})
    evidence_refs = filled.get("evidence_refs") or []
    non_claims = filled.get("non_claims") or []
    artifacts = task.get("artifact_refs", [])
    if not evidence_refs and not artifacts and not non_claims:
        blockers.append({"code": "evidence.missing",
                         "message": "Attach evidence or declare explicit non-claims before closeout."})
    if not (filled.get("result") or "").strip():
        blockers.append({"code": "result.missing", "message": "Result is required for closeout."})
    status = "blocked" if blockers else "ok"
    return {
        "template_id": "task_closeout.v1",
        "status": status,
        "blockers": blockers,
        "warnings": warnings,
        "default_claims": DEFAULT_CLOSEOUT_CLAIMS,
        "review_required": review_required,
        "next_required_evidence": [b["message"] for b in blockers],
    }


SMART_TEMPLATES = [
    {"template_id": "search.v1", "title": "Search", "purpose": "Discovery only; hydrate from event truth before proof."},
    {"template_id": "new_task.v1", "title": "New task", "purpose": "Register a governed work item with intent and DoD."},
    {"template_id": "session_bind.v1", "title": "Session bind", "purpose": "Bind work to a provenance-tracked session."},
    {"template_id": "evidence_attach.v1", "title": "Evidence attach", "purpose": "Attach logs/docs/receipts; sanitize before reuse."},
    {"template_id": "checkpoint.v1", "title": "Checkpoint", "purpose": "Record progress, last-verified, next step or trap."},
    {"template_id": "risk.v1", "title": "Risk evaluation", "purpose": "Five-dimension risk score and approval routing."},
    {"template_id": "approval.v1", "title": "Approval", "purpose": "Record reviewer decision, conditions and checklist."},
    {"template_id": "regulatory_update.v1", "title": "Regulatory update", "purpose": "Update evidence posture (not legal advice)."},
    {"template_id": "access_log.v1", "title": "Access log", "purpose": "Who viewed, exported, approved or changed."},
    {"template_id": "proof_packet.v1", "title": "Proof Packet", "purpose": "Deterministic export with hash-chain root and non-claims."},
    {"template_id": "task_closeout.v1", "title": "Task closeout", "purpose": "Blocked until evidence or non-claims are explicit."},
]


# ---------------- helpers ----------------
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def sha256_hex(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def clean(doc):
    if doc:
        doc.pop("_id", None)
    return doc


def actor_from_user(user: dict) -> dict:
    return {"type": "user", "id": user.get("user_id"), "name": user.get("name", "User")}


async def next_task_id(org_id: str) -> str:
    doc = await db.bb_counters.find_one_and_update(
        {"org_id": org_id},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return f"BB-{TASK_SEQ_START + int(doc['seq'])}"


async def append_event(org_id, stream, etype, actor, payload,
                       task_id=None, session_id=None, signal_id=None):
    ts = now_iso()
    ev = {
        "event_id": uid("bbev"),
        "org_id": org_id,
        "stream": stream,           # task | session | signal
        "type": etype,
        "task_id": task_id,
        "session_id": session_id,
        "signal_id": signal_id,
        "actor": actor,
        "payload": payload or {},
        "ts": ts,
    }
    # Per-task append-only hash chain (tamper-evident; not tamper-proof).
    if task_id:
        prev = await db.bb_events.find_one(
            {"org_id": org_id, "task_id": task_id, "idx": {"$exists": True}},
            sort=[("idx", -1)],
        )
        idx = (prev["idx"] + 1) if prev else 0
        prev_hash = prev["hash"] if prev else ""
        ev["idx"] = idx
        ev["prev_hash"] = prev_hash
        ev["hash"] = sha256_hex(_chain_core(ev))
    await db.bb_events.insert_one(ev)
    return clean(dict(ev))


def _chain_core(ev: dict) -> dict:
    """Stable subset of an event used to compute its chain hash."""
    return {
        "event_id": ev["event_id"], "org_id": ev["org_id"], "task_id": ev["task_id"],
        "type": ev["type"], "actor_id": (ev.get("actor") or {}).get("id"),
        "payload": ev.get("payload", {}), "ts": ev["ts"],
        "idx": ev["idx"], "prev_hash": ev["prev_hash"],
    }


def verify_chain(events: list) -> dict:
    """Recompute the per-task hash chain and report integrity."""
    chained = sorted([e for e in events if "hash" in e and "idx" in e], key=lambda e: e["idx"])
    intact = True
    prev_hash = ""
    for e in chained:
        recomputed = sha256_hex(_chain_core({**e, "prev_hash": prev_hash}))
        if e.get("prev_hash") != prev_hash or recomputed != e["hash"]:
            intact = False
            break
        prev_hash = e["hash"]
    return {
        "total": len(events),
        "chained": len(chained),
        "unchained": len(events) - len(chained),
        "intact": intact and len(chained) > 0,
        "head": prev_hash,
    }


async def notify(org_id, ntype, title, message, link=None):
    """Mirror Stacklight in-app notifications so escalations surface in the bell."""
    await db.notifications.insert_one({
        "notification_id": uid("ntf"),
        "org_id": org_id,
        "user_id": None,
        "type": ntype,
        "title": title,
        "message": message,
        "link": link,
        "read": False,
        "created_at": now_iso(),
    })


def recompute(task: dict) -> dict:
    """Compute derived debt flags + counts. Source of the spec's derived queues."""
    acceptance = task.get("acceptance_criteria", [])
    checkpoints = task.get("checkpoints", [])
    signals = task.get("signals", [])
    artifacts = task.get("artifact_refs", [])
    closeout = task.get("closeout") or {}
    status = task.get("status", "open")

    open_signals = [s for s in signals if s.get("status") != "resolved"]
    blocking_open = [s for s in open_signals if s.get("type") in ("blocker", "escalation")]

    has_dod = len(acceptance) > 0
    has_context = len(checkpoints) > 0
    has_owner = bool(task.get("owner_label"))
    is_open = status in OPEN_STATUSES
    is_blocked = status == "blocked" or len(blocking_open) > 0
    is_done = status == "done"
    has_evidence = bool(closeout.get("evidence_refs")) or len(artifacts) > 0

    task["flags"] = {
        "has_dod": has_dod,
        "has_context": has_context,
        "has_owner": has_owner,
        "is_open": is_open,
        "is_blocked": is_blocked,
        "is_done": is_done,
        "ready": is_open and has_dod and has_owner and not is_blocked,
        "missing_dod": is_open and not has_dod,
        "missing_context": is_open and not has_context,
        "missing_evidence": is_done and not has_evidence,
    }
    task["counts"] = {
        "acceptance": len(acceptance),
        "acceptance_done": len([a for a in acceptance if a.get("done")]),
        "checkpoints": len(checkpoints),
        "traps": len([c for c in checkpoints if c.get("type") == "trap"]),
        "signals": len(signals),
        "open_signals": len(open_signals),
        "artifacts": len(artifacts),
    }
    task["updated_at"] = now_iso()
    return task


LIST_PROJECTION = {
    "_id": 0,
    "checkpoints": 0,
    "signals": 0,
    "acceptance_criteria": 0,
    "artifact_refs": 0,
    "session_ids": 0,
}


async def get_task_or_404(org_id: str, task_id: str) -> dict:
    task = await db.bb_tasks.find_one({"org_id": org_id, "task_id": task_id}, {"_id": 0})
    if not task:
        raise HTTPException(404, "Task not found")
    return task


async def save_task(task: dict):
    recompute(task)
    await db.bb_tasks.update_one(
        {"org_id": task["org_id"], "task_id": task["task_id"]},
        {"$set": task},
        upsert=True,
    )
    return task


async def resolve_link_names(org_id, linked_tool_id, linked_incident_id):
    tool_name = None
    incident_title = None
    if linked_tool_id:
        t = await db.tools.find_one({"org_id": org_id, "tool_id": linked_tool_id}, {"_id": 0, "name": 1})
        tool_name = (t or {}).get("name")
    if linked_incident_id:
        inc = await db.incidents.find_one({"org_id": org_id, "incident_id": linked_incident_id}, {"_id": 0, "title": 1})
        incident_title = (inc or {}).get("title")
    return tool_name, incident_title


# ---------------- Proof Desk: confidence + proof packet ----------------
import re as _re


def auto_confidence_artifact(a: dict) -> str:
    """Auto claim-confidence for an attached artifact (canonical v1 classes)."""
    kind = a.get("kind")
    if kind in ("url", "commit", "report", "file"):
        return "claimed"
    return "inferred"


def auto_confidence_ref(ref: str) -> str:
    ref = (ref or "").strip()
    if not ref:
        return "missing"
    if _re.match(r"^https?://", ref) or _re.match(r"^[0-9a-f]{7,40}$", ref):
        return "claimed"
    return "inferred"


def auto_confidence_closeout(task: dict) -> str:
    co = task.get("closeout") or {}
    if not co:
        return "not_claimed"
    verified = any(s.get("type") == "verification" and s.get("status") == "resolved"
                   for s in task.get("signals", []))
    if verified:
        return "verified"
    if co.get("result_hash"):
        return "claimed"
    return "inferred"


def _eff(overrides: dict, item_id: str, auto: str) -> str:
    """Effective confidence: a stored override (migrated from legacy labels if
    needed) wins, else the auto class. Non-canonical values fall back to auto."""
    o = overrides.get(item_id)
    o = LEGACY_CONFIDENCE_MAP.get(o, o)
    return o if o in CONFIDENCE_CLASSES else auto


# ---------------- IF-3857 v1 serialization (event envelope + proof packet) ----------------
_ID_BAD = _re.compile(r"[^A-Za-z0-9_.:-]")
_ID_LEAD = _re.compile(r"^[^A-Za-z0-9]+")


def _safe_id(value, fallback: str = "id") -> str:
    """Coerce an arbitrary string into a v1 `id` (`^[A-Za-z0-9][A-Za-z0-9_.:-]*$`, 2..128)."""
    s = _ID_LEAD.sub("", _ID_BAD.sub("-", str(value or "").strip()))
    if len(s) < 2:
        s = fallback
    return s[:128]


# Internal event-type → canonical v1 event_type enum.
V1_EVENT_TYPE_MAP = {
    "task.created": "task.created",
    "governance.asset.registered": "governance.asset.registered",
    "task.status_changed": "task.updated",
    "task.acceptance_set": "task.updated",
    "task.checkpoint": "checkpoint.written",
    "evidence.attached": "evidence.attached",
    "task.closeout_blocked": "task.updated",
    "task.closed": "task.closed",
    "approval.decided": "approval.decided",
    "approval.requested": "approval.requested",
    "access.logged": "access.logged",
    "risk.evaluated": "risk.evaluated",
    "session.bound": "session.bound",
    "task.claim_boundary_set": "claim_boundary.evaluated",
    "task.confidence_set": "task.updated",
    "signal.resolved": "signal.raised",
}


def map_v1_event_type(t: str) -> str:
    if t in V1_EVENT_TYPE_MAP:
        return V1_EVENT_TYPE_MAP[t]
    if t.startswith("signal."):
        return "signal.raised"
    if t.startswith("session."):
        return "lifecycle.applied"
    if t.startswith("task."):
        return "task.updated"
    return "lifecycle.applied"


def _v1_scope(org_id: str, task: dict):
    harness = task.get("harness") or {}
    tenant = _safe_id(org_id, "ten-unknown")
    project = _safe_id(task.get("linked_tool_id") or "default", "default")
    sessions = task.get("session_ids") or []
    session_id = _safe_id(sessions[0], f"sess-{task['task_id']}") if sessions else _safe_id(f"sess-{task['task_id']}")
    agent_id = _safe_id(harness.get("agent_id") or "agent-unbound")
    principal_id = _safe_id(harness.get("principal_id") or (task.get("created_by") or {}).get("id") or "principal-unknown")
    return tenant, project, session_id, agent_id, principal_id


def serialize_event_v1(org_id: str, task: dict, ev: dict, prev_hash) -> dict:
    """Serialize one internal event into a canonical if.blackboard.governance_event.v1 envelope."""
    tenant, project, session_id, agent_id, principal_id = _v1_scope(org_id, task)
    actor = ev.get("actor") or {}
    is_agent = actor.get("type") == "agent"
    harness = task.get("harness") or {}
    source_harness = harness.get("source_harness")
    if source_harness not in ("rook", "byo", "api", "mcp", "operator_admin"):
        source_harness = "rook" if is_agent else "api"
    ts = ev.get("ts") or now_iso()
    eid = _safe_id(ev.get("event_id"), "evt")
    ev_agent = _safe_id(actor.get("agent_id") or agent_id) if is_agent else agent_id
    ev_principal = _safe_id(actor.get("id") or principal_id)
    envelope = {
        "schema_version": EVENT_SCHEMA_VERSION,
        "event_id": eid,
        "tenant_id": tenant,
        "workspace_id": tenant,
        "project_id": project,
        "task_id": _safe_id(task["task_id"]),
        "session_id": _safe_id(ev.get("session_id") or session_id),
        "agent_id": ev_agent,
        "principal_id": ev_principal,
        "event_type": map_v1_event_type(ev.get("type", "")),
        "source_harness": source_harness,
        "transport_class": "https_api",
        "transport_attestation": {
            "origin_class": "managed_edge",
            "attested_by": _safe_id(f"att-{eid}"),
            "observed_at": ts,
        },
        "payload": ev.get("payload") or {},
        "evidence_refs": [],
        "policy_hash": gc.sha256_uri({"policy": "blackboard.default.v1"}),
        "redaction_policy_id": "redact_v1",
        "idempotency_key": f"idem-{eid}-{ev.get('idx', 0)}".ljust(16, "0")[:200],
        "prev_hash": prev_hash,
        "integrity": {
            "integrity_class": "hash_bound",
            "payload_sha256": "sha256:placeholder",
            "canonicalization": "json-c14n-v1",
            "key_id": HASH_KEY_ID,
        },
        "event_hash": "sha256:placeholder",
        "created_at": ts,
    }
    envelope["integrity"]["payload_sha256"] = gc.expected_payload_hash(envelope)
    envelope["event_hash"] = gc.expected_event_hash(envelope)
    return envelope


def serialize_chain_v1(org_id: str, task: dict, events: list) -> list:
    chain = []
    prev = None
    for ev in events:
        env = serialize_event_v1(org_id, task, ev, prev)
        chain.append(env)
        prev = env["event_hash"]
    return chain


_EVIDENCE_TYPE_MAP = {"url": "external_ref", "commit": "commit", "report": "document",
                      "file": "artifact", "other": "artifact"}


def _hex64(value) -> str:
    s = str(value or "")
    return s if _re.fullmatch(r"[a-f0-9]{64}", s) else gc.sha256_hex({"v": s})


def build_v1_evidence_refs(task: dict) -> list:
    overrides = task.get("confidence_overrides", {}) or {}
    co = task.get("closeout") or {}
    refs = []
    for a in task.get("artifact_refs", []):
        auto = auto_confidence_artifact(a)
        conf = _eff(overrides, a["id"], auto)
        uri = (a.get("ref") or "").strip() or f"internal://artifact/{a['id']}"
        refs.append({
            "artifact_id": _safe_id(a["id"], "art"),
            "uri": uri[:2048],
            "evidence_type": _EVIDENCE_TYPE_MAP.get(a.get("kind"), "artifact"),
            "sha256": gc.sha256_hex({"id": a["id"], "ref": a.get("ref")}),
            "confidence": conf if conf in CLAIM_CLASSES else "claimed",
            "redaction": a.get("redaction") if a.get("redaction") in REDACTION_STATES else "none",
            "content_trust": "trusted_internal",
            "captured_at": a.get("ts") or now_iso(),
            "source": "artifact",
        })
    for i, ref in enumerate(co.get("evidence_refs", []) or []):
        iid = f"ref:{i}"
        auto = auto_confidence_ref(ref)
        conf = _eff(overrides, iid, auto)
        refs.append({
            "artifact_id": _safe_id(f"ref-{i}", "ref"),
            "uri": (str(ref).strip() or f"internal://ref/{i}")[:2048],
            "evidence_type": "external_ref",
            "sha256": gc.sha256_hex({"ref": ref}),
            "confidence": conf if conf in CLAIM_CLASSES else "claimed",
            "redaction": "none",
            "content_trust": "customer_asserted",
            "captured_at": co.get("closed_at") or now_iso(),
            "source": "closeout_ref",
        })
    if co.get("result_hash"):
        auto = auto_confidence_closeout(task)
        conf = _eff(overrides, "closeout", auto)
        refs.append({
            "artifact_id": "closeout-seal",
            "uri": f"sha256:{co['result_hash']}"[:2048],
            "evidence_type": "receipt",
            "sha256": _hex64(co["result_hash"]),
            "confidence": conf if conf in CLAIM_CLASSES else "claimed",
            "redaction": "none",
            "content_trust": "trusted_internal",
            "captured_at": co.get("closed_at") or now_iso(),
            "source": "closeout_seal",
        })
    return refs


def build_claim_summary(task: dict, evidence_refs: list):
    summary = {c: 0 for c in CLAIM_CLASSES}
    for er in evidence_refs:
        c = er.get("confidence")
        if c in summary:
            summary[c] += 1
    blocked_claims = []
    for clm in task.get("claims", []):
        cls = clm.get("class")
        if cls in summary:
            summary[cls] += 1
        if cls == "blocked":
            blocked_claims.append({
                "claim": str(clm.get("claim", "claim"))[:300],
                "reason": "Blocked pending evidence or review."[:500],
            })
    # Semantic correctness is never an automatic claim (mandatory boundary).
    blocked_claims.append({
        "claim": "Work was semantically correct",
        "reason": "Requires a human review event or domain verifier event before Blackboard may state it.",
    })
    summary["blocked"] += 1
    return summary, blocked_claims


def build_non_claims(task: dict) -> list:
    nc = list(DEFAULT_NON_CLAIMS)
    co = task.get("closeout") or {}
    for x in co.get("non_claims", []) or []:
        x = str(x).strip()
        if x and x not in nc:
            nc.append(x[:500])
    if not any("semantic correctness" in s.lower() for s in nc):
        nc.append("Receipt proves artifact bytes and integrity, not semantic correctness.")
    return nc[:50]


async def build_packet_v1(org_id: str, task: dict, packet_status: str = "final"):
    """Assemble a canonical if.blackboard.proof_packet.v1 that passes the verifier.

    Returns (packet, v1_events). Integrity is hash-bound (deterministic SHA-256);
    the shape already carries the optional signature/receipt slots so a future
    signed / signed_and_receipted class can be added without changing the schema.
    """
    task_id = task["task_id"]
    events = await db.bb_events.find({"org_id": org_id, "task_id": task_id}, {"_id": 0}).to_list(5000)
    events.sort(key=lambda e: (e.get("idx", 1_000_000), e.get("ts", "")))
    v1_events = serialize_chain_v1(org_id, task, events)

    tenant, project, session_id, agent_id, principal_id = _v1_scope(org_id, task)
    session_ids = [_safe_id(s) for s in (task.get("session_ids") or [])] or [session_id]

    if v1_events:
        first_id = v1_events[0]["event_id"]
        last_id = v1_events[-1]["event_id"]
        count = len(v1_events)
        chain_root = gc.sha256_uri([e["event_hash"] for e in v1_events])
    else:
        first_id = last_id = _safe_id(f"evt-{task_id}")
        count = 1
        chain_root = gc.sha256_uri({"task": task_id})

    access = await db.bb_access_log.find(
        {"org_id": org_id, "task_id": task_id}, {"_id": 0, "access_id": 1}
    ).to_list(500)
    access_ids = [_safe_id(a.get("access_id") or f"acc-{i}", f"acc-{i}") for i, a in enumerate(access)]

    evidence_refs = build_v1_evidence_refs(task)
    summary, blocked_claims = build_claim_summary(task, evidence_refs)

    red_summary = {"none": 0, "partial": 0, "removed": 0}
    for er in evidence_refs:
        red_summary[er["redaction"]] = red_summary.get(er["redaction"], 0) + 1

    packet = {
        "schema_version": PACKET_SCHEMA_VERSION,
        "packet_id": _safe_id(f"pp-{task_id}-{uuid.uuid4().hex[:8]}", "pp"),
        "tenant_id": tenant,
        "workspace_id": tenant,
        "project_id": project,
        "task_ids": [_safe_id(task_id)],
        "session_ids": session_ids,
        "event_range": {"first_event_id": first_id, "last_event_id": last_id, "event_count": count},
        "hash_chain_root": chain_root,
        "evidence_refs": evidence_refs,
        "claim_boundary": {
            "decision_id": _safe_id(f"cb-{task_id}", "cb"),
            "engine_version": "if.blackboard.claim_boundary.v1",
            "evaluated_at": now_iso(),
            "summary": summary,
            "blocked_claims": blocked_claims,
        },
        "redaction_manifest": {
            "manifest_id": _safe_id(f"redact-{task_id}", "redact"),
            "policy_id": "redact_v1",
            "manifest_sha256": "sha256:placeholder",
            "applied_at": now_iso(),
            "summary": red_summary,
        },
        "access_log_ids": access_ids,
        "non_claims": build_non_claims(task),
        "assembled_at": now_iso(),
        "packet_status": packet_status,
    }
    packet["redaction_manifest"]["manifest_sha256"] = gc.expected_redaction_manifest_hash(packet)
    packet["integrity"] = {
        "packet_sha256": "sha256:placeholder",
        "manifest_sha256": packet["redaction_manifest"]["manifest_sha256"],
        "canonicalization": "json-c14n-v1",
        "key_id": HASH_KEY_ID,
        "integrity_class": "hash_bound",
    }
    packet["integrity"]["packet_sha256"] = gc.expected_packet_hash(packet)
    return packet, v1_events


async def build_proof_packet(org_id: str, task: dict) -> dict:
    """Assemble the curated instruction -> proof bundle for a task."""
    overrides = task.get("confidence_overrides", {}) or {}
    events = await db.bb_events.find({"org_id": org_id, "task_id": task["task_id"]}, {"_id": 0}).to_list(5000)
    events.sort(key=lambda e: (e.get("idx", 1_000_000), e.get("ts", "")))

    # Evidence items (artifacts + sealed closeout evidence refs + closeout seal)
    evidence = []
    for a in task.get("artifact_refs", []):
        auto = auto_confidence_artifact(a)
        evidence.append({
            "id": a["id"], "source": "artifact", "kind": a.get("kind"),
            "ref": a.get("ref"), "label": a.get("label") or a.get("ref"),
            "auto_confidence": auto, "confidence": _eff(overrides, a["id"], auto),
        })
    co = task.get("closeout") or {}
    for i, ref in enumerate(co.get("evidence_refs", []) or []):
        iid = f"ref:{i}"
        auto = auto_confidence_ref(ref)
        evidence.append({
            "id": iid, "source": "closeout_ref", "kind": "evidence",
            "ref": ref, "label": ref,
            "auto_confidence": auto, "confidence": _eff(overrides, iid, auto),
        })
    if co:
        auto = auto_confidence_closeout(task)
        evidence.append({
            "id": "closeout", "source": "closeout_seal", "kind": "seal",
            "ref": co.get("result_hash"), "label": "Sealed closeout (SHA-256)",
            "auto_confidence": auto, "confidence": _eff(overrides, "closeout", auto),
        })

    summary = {c: 0 for c in CONFIDENCE_CLASSES}
    for e in evidence:
        summary[e["confidence"]] = summary.get(e["confidence"], 0) + 1

    # Session lineage
    sessions = []
    if task.get("session_ids"):
        sessions = await db.bb_sessions.find(
            {"org_id": org_id, "session_id": {"$in": task["session_ids"]}},
            {"_id": 0, "session_id": 1, "label": 1, "agent": 1, "status": 1, "started_at": 1},
        ).to_list(100)

    integrity = verify_chain(events)
    integrity["result_hash"] = co.get("result_hash")

    # Receipts (if.trace adjacency not wired natively; expose internal seals honestly)
    receipts = []
    if co.get("result_hash"):
        receipts.append({"kind": "sha256", "scope": "closeout", "ref": co["result_hash"],
                         "signed": False, "note": "Internal append-only seal; not an if.trace receipt."})
    if integrity.get("head"):
        receipts.append({"kind": "event_chain_head", "scope": "events", "ref": integrity["head"],
                         "signed": False, "note": "Tamper-evident SHA-256 event-chain head."})

    # Access log summary (who viewed/exported this proof surface)
    access = await db.bb_access_log.find(
        {"org_id": org_id, "task_id": task["task_id"]}, {"_id": 0}
    ).sort("ts", -1).to_list(25)
    access_summary = [{"viewer": a.get("viewer_name"), "viewer_type": a.get("viewer_type"),
                       "surface": a.get("surface"), "ts": a.get("ts")} for a in access]

    harness = task.get("harness", {}) or {}
    packet = {
        "product_id": "if.blackboard",
        "artifact_kind": "proof_packet",
        "packet_version": "1.0",
        "product": "Prooflight Proof Packet",
        "generated_at": now_iso(),
        "generated_utc": now_iso(),
        "tenant_id": org_id,
        "workspace_id": org_id,
        "project_id": task.get("linked_tool_id") or "default",
        "task": {
            "task_id": task["task_id"], "title": task.get("title"),
            "description": task.get("description"), "status": task.get("status"),
            "priority": task.get("priority"), "intent": task.get("intent"),
            "result": task.get("result"),
        },
        "authorization": {
            "created_by": task.get("created_by"),
            "owner": task.get("owner_label"),
            "created_at": task.get("created_at"),
            "principal_id": harness.get("principal_id"),
            "agent_id": harness.get("agent_id"),
            "sid": harness.get("sid"),
            "source_harness": harness.get("source_harness"),
        },
        "scope": {
            "linked_tool": task.get("linked_tool_name"),
            "linked_tool_id": task.get("linked_tool_id"),
            "linked_incident": task.get("linked_incident_title"),
            "acceptance_criteria": task.get("acceptance_criteria", []),
        },
        "session_lineage": sessions,
        "sessions": sessions,
        "checkpoints": task.get("checkpoints", []),
        "signals": task.get("signals", []),
        "evidence": evidence,
        "confidence_summary": summary,
        "receipts": receipts,
        "access_log_summary": access_summary,
        "redactions": [],
        "closeout": co or None,
        "claim_boundary": {**EMPTY_CLAIM, **(task.get("claim_boundary") or {})},
        "integrity": integrity,
        "events": events,
        "disclaimer": ("Proof Desk inside a governed agent harness. Evidence carries a "
                       "canonical claim-confidence class (verified / claimed / inferred / "
                       "stale / missing / blocked / not_claimed); semantic correctness is "
                       "never auto-claimed. Append-only and tamper-evident where chained; "
                       "hash-bound, not signed; not a compliance, safety, or legal "
                       "conclusion by itself."),
    }
    # Canonical IF-3857 Proof Packet v1 + its verifier result (contract truth).
    packet_v1, v1_events = await build_packet_v1(org_id, task)
    packet["v1"] = packet_v1
    packet["v1_events"] = v1_events
    packet["verification"] = gc.validate_payload("packet", packet_v1)
    return packet


async def record_access(org_id, task_id, user, surface):
    await db.bb_access_log.insert_one({
        "access_id": uid("acc"),
        "org_id": org_id,
        "task_id": task_id,
        "viewer_id": user.get("user_id"),
        "viewer_name": user.get("name"),
        "viewer_type": "user",
        "surface": surface,
        "ts": now_iso(),
    })


# ---------------- core mutators (shared by UI + agent ingest) ----------------
async def core_create_task(org_id, actor, body: dict) -> dict:
    task_id = await next_task_id(org_id)
    acceptance = [{"id": uid("dod"), "text": str(t), "done": False}
                  for t in (body.get("acceptance_criteria") or []) if str(t).strip()]
    tool_name, incident_title = await resolve_link_names(
        org_id, body.get("linked_tool_id"), body.get("linked_incident_id"))
    task = {
        "task_id": task_id,
        "internal_id": uid("bbt"),
        "org_id": org_id,
        "title": (body.get("title") or "").strip() or "Untitled task",
        "description": body.get("description", ""),
        "status": "open",
        "priority": body.get("priority") if body.get("priority") in PRIORITIES else "medium",
        "owner_label": (body.get("owner_label") or "").strip(),
        "intent": body.get("intent", ""),
        "result": "",
        "acceptance_criteria": acceptance,
        "checkpoints": [],
        "signals": [],
        "artifact_refs": [],
        "session_ids": [],
        "closeout": None,
        "risk": None,
        "approval": None,
        "claims": [],
        "claim_boundary": {k: [] for k in CLAIM_KEYS},
        "confidence_overrides": {},
        "harness": {
            "agent_id": body.get("agent_id"),
            "sid": body.get("sid"),
            "principal_id": body.get("principal_id"),
            "source_harness": body.get("source_harness"),
        },
        "linked_tool_id": body.get("linked_tool_id"),
        "linked_tool_name": tool_name,
        "linked_incident_id": body.get("linked_incident_id"),
        "linked_incident_title": incident_title,
        "created_by": actor,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await append_event(org_id, "task", "task.created", actor,
                       {"title": task["title"], "priority": task["priority"]}, task_id=task_id)
    await append_event(org_id, "task", "governance.asset.registered", actor,
                       {"asset_id": task_id, "title": task["title"]}, task_id=task_id)
    if body.get("session_id"):
        await _bind(org_id, actor, task, body["session_id"])
    await save_task(task)
    return task


async def core_set_status(org_id, actor, task_id, status, note=""):
    if status not in TASK_STATUSES:
        raise HTTPException(400, f"Invalid status. One of {TASK_STATUSES}")
    task = await get_task_or_404(org_id, task_id)
    prev = task["status"]
    task["status"] = status
    await append_event(org_id, "task", "task.status_changed", actor,
                       {"from": prev, "to": status, "note": note}, task_id=task_id)
    return await save_task(task)


async def core_set_acceptance(org_id, actor, task_id, criteria: list):
    task = await get_task_or_404(org_id, task_id)
    existing = {c["id"]: c for c in task.get("acceptance_criteria", [])}
    new_list = []
    for c in criteria:
        text = str(c.get("text", "")).strip()
        if not text:
            continue
        cid = c.get("id") or uid("dod")
        done = bool(c.get("done", existing.get(cid, {}).get("done", False)))
        new_list.append({"id": cid, "text": text, "done": done})
    task["acceptance_criteria"] = new_list
    await append_event(org_id, "task", "task.acceptance_set", actor,
                       {"count": len(new_list)}, task_id=task_id)
    return await save_task(task)


async def core_add_checkpoint(org_id, actor, task_id, ctype, body_text, artifact_refs=None):
    if ctype not in CHECKPOINT_TYPES:
        raise HTTPException(400, f"Invalid checkpoint type. One of {CHECKPOINT_TYPES}")
    task = await get_task_or_404(org_id, task_id)
    cp = {
        "id": uid("cp"),
        "type": ctype,
        "body": body_text,
        "artifact_refs": artifact_refs or [],
        "actor": actor,
        "ts": now_iso(),
    }
    task.setdefault("checkpoints", []).append(cp)
    await append_event(org_id, "task", "task.checkpoint", actor,
                       {"checkpoint_type": ctype, "body": body_text}, task_id=task_id)
    return await save_task(task)


async def core_add_signal(org_id, actor, task_id, stype, body_text):
    if stype not in SIGNAL_TYPES:
        raise HTTPException(400, f"Invalid signal type. One of {SIGNAL_TYPES}")
    task = await get_task_or_404(org_id, task_id)
    sig = {
        "id": uid("sig"),
        "type": stype,
        "body": body_text,
        "status": "open" if stype in ("blocker", "help", "escalation") else "resolved",
        "actor": actor,
        "ts": now_iso(),
        "resolved_at": None,
        "resolution": "",
    }
    task.setdefault("signals", []).append(sig)
    await append_event(org_id, "signal", f"signal.{stype}", actor,
                       {"body": body_text}, task_id=task_id, signal_id=sig["id"])
    if stype in ("blocker", "escalation"):
        await notify(org_id, "blackboard",
                     f"Blackboard {stype}: {task['task_id']}",
                     (body_text or task["title"])[:140],
                     link=f"/blackboard/{task_id}")
    return await save_task(task)


async def core_resolve_signal(org_id, actor, task_id, signal_id, resolution=""):
    task = await get_task_or_404(org_id, task_id)
    found = False
    for s in task.get("signals", []):
        if s["id"] == signal_id:
            s["status"] = "resolved"
            s["resolved_at"] = now_iso()
            s["resolution"] = resolution
            found = True
            break
    if not found:
        raise HTTPException(404, "Signal not found")
    await append_event(org_id, "signal", "signal.resolved", actor,
                       {"resolution": resolution}, task_id=task_id, signal_id=signal_id)
    return await save_task(task)


async def core_add_artifact(org_id, actor, task_id, kind, ref, label="", redaction="none"):
    task = await get_task_or_404(org_id, task_id)
    art = {
        "id": uid("art"),
        "kind": kind if kind in ARTIFACT_KINDS else "other",
        "ref": ref,
        "label": label or ref,
        "redaction": redaction if redaction in REDACTION_STATES else "none",
        "ts": now_iso(),
        "actor": actor,
    }
    task.setdefault("artifact_refs", []).append(art)
    await append_event(org_id, "task", "evidence.attached", actor,
                       {"kind": art["kind"], "ref": ref, "redaction": art["redaction"]}, task_id=task_id)
    return await save_task(task)


async def core_closeout(org_id, actor, task_id, result, outcome, evidence_refs=None, non_claims=None):
    if outcome not in OUTCOMES:
        raise HTTPException(400, f"Invalid outcome. One of {OUTCOMES}")
    task = await get_task_or_404(org_id, task_id)
    evidence_refs = evidence_refs or []
    non_claims = non_claims or []
    filled = {"result": result, "outcome": outcome, "evidence_refs": evidence_refs, "non_claims": non_claims}
    validation = validate_closeout(task, filled)
    blocked = validation["status"] == "blocked"
    closed_at = now_iso()
    payload = {
        "task_id": task_id, "result": result, "outcome": outcome,
        "evidence_refs": evidence_refs, "non_claims": non_claims,
        "acceptance_criteria": task.get("acceptance_criteria", []), "closed_at": closed_at,
    }
    result_hash = sha256_hex(payload)
    task["result"] = result
    task["closeout"] = {
        "result": result,
        "outcome": outcome,
        "evidence_refs": evidence_refs,
        "non_claims": non_claims or list(DEFAULT_NON_CLAIMS),
        "result_hash": result_hash,
        "closeout_status": validation["status"],
        "closeout_blockers": [b["code"] for b in validation["blockers"]],
        "blocker_detail": validation["blockers"],
        "closed_by": actor,
        "closed_at": closed_at,
    }
    if not task.get("claims"):
        task["claims"] = [{"id": uid("clm"), **c} for c in DEFAULT_CLOSEOUT_CLAIMS]
    if blocked:
        task["status"] = "in_review"
        await append_event(org_id, "task", "task.closeout_blocked", actor,
                           {"blockers": task["closeout"]["closeout_blockers"]}, task_id=task_id)
    else:
        task["status"] = "done"
        await append_event(org_id, "task", "task.closed", actor,
                           {"outcome": outcome, "result_hash": result_hash}, task_id=task_id)
    return await save_task(task)


async def core_record_approval(org_id, actor, task_id, decision, reviewer="", role="",
                               conditions="", notes="", checklist=None):
    if decision not in ("approved", "rejected", "needs_changes"):
        raise HTTPException(400, "decision must be approved | rejected | needs_changes")
    task = await get_task_or_404(org_id, task_id)
    task["approval"] = {
        "decision": decision,
        "reviewer": reviewer or actor.get("name"),
        "role": role,
        "conditions": conditions,
        "notes": notes,
        "checklist": checklist or [],
        "decided_by": actor,
        "decided_at": now_iso(),
    }
    await append_event(org_id, "task", "approval.decided", actor,
                       {"decision": decision, "reviewer": task["approval"]["reviewer"]}, task_id=task_id)
    await append_event(org_id, "task", "access.logged", actor,
                       {"action": "approval", "decision": decision}, task_id=task_id)
    return await save_task(task)


async def core_evaluate_risk(org_id, actor, task_id, risk_inputs):
    task = await get_task_or_404(org_id, task_id)
    risk = evaluate_risk(risk_inputs or {})
    task["risk"] = risk
    if risk.get("regulatory_posture"):
        task["regulatory_posture"] = risk["regulatory_posture"]
    await append_event(org_id, "task", "risk.evaluated", actor,
                       {"risk_score": risk["risk_score"], "risk_tier": risk["risk_tier"]}, task_id=task_id)
    if risk.get("review_required"):
        await append_event(org_id, "task", "approval.requested", actor,
                           {"route": risk["approval_route"], "tier": risk["risk_tier"]}, task_id=task_id)
    await save_task(task)
    return risk


async def _bind(org_id, actor, task: dict, session_id: str):
    sess = await db.bb_sessions.find_one({"org_id": org_id, "session_id": session_id}, {"_id": 0})
    if not sess:
        raise HTTPException(404, "Session not found")
    if session_id not in task.get("session_ids", []):
        task.setdefault("session_ids", []).append(session_id)
    await db.bb_sessions.update_one(
        {"org_id": org_id, "session_id": session_id},
        {"$addToSet": {"task_ids": task["task_id"]},
         "$set": {"last_activity": now_iso()}},
    )
    await append_event(org_id, "session", "session.bound", actor,
                       {"session_id": session_id}, task_id=task["task_id"], session_id=session_id)


# ---------------- entitlement gate ----------------
async def org_features(org_id: str) -> dict:
    org = await db.organizations.find_one({"org_id": org_id}, {"_id": 0, "features": 1})
    return (org or {}).get("features", {}) or {}


async def require_blackboard(user: dict = Depends(get_current_user)) -> dict:
    feats = await org_features(user["org_id"])
    if not feats.get("blackboard"):
        raise HTTPException(
            status_code=402,
            detail="Blackboard is a premium add-on. Ask an organization admin to enable it in Settings.",
        )
    return user


# ---------------- request models ----------------
class TaskCreate(BaseModel):
    title: str
    description: str = ""
    priority: str = "medium"
    owner_label: str = ""
    intent: str = ""
    acceptance_criteria: List[str] = Field(default_factory=list)
    linked_tool_id: Optional[str] = None
    linked_incident_id: Optional[str] = None
    session_id: Optional[str] = None


class StatusUpdate(BaseModel):
    status: str
    note: str = ""


class AcceptanceItem(BaseModel):
    id: Optional[str] = None
    text: str
    done: bool = False


class AcceptanceUpdate(BaseModel):
    criteria: List[AcceptanceItem] = Field(default_factory=list)


class CheckpointCreate(BaseModel):
    type: str
    body: str
    artifact_refs: List[str] = Field(default_factory=list)


class SignalCreate(BaseModel):
    type: str
    body: str


class SignalResolve(BaseModel):
    resolution: str = ""


class ArtifactCreate(BaseModel):
    kind: str = "url"
    ref: str
    label: str = ""


class CloseoutCreate(BaseModel):
    result: str
    outcome: str = "success"
    evidence_refs: List[str] = Field(default_factory=list)


class ClaimBoundaryUpdate(BaseModel):
    verified: List[str] = Field(default_factory=list)
    design_partner: List[str] = Field(default_factory=list)
    roadmap: List[str] = Field(default_factory=list)
    not_claimed: List[str] = Field(default_factory=list)


class ConfidenceSet(BaseModel):
    item_id: str
    confidence: str  # one of CONFIDENCE_CLASSES, or "auto" to clear


class SessionCreate(BaseModel):
    label: str = ""
    agent: str = ""


class BindSession(BaseModel):
    session_id: str


class EntitlementUpdate(BaseModel):
    enabled: bool


class ApiKeyCreate(BaseModel):
    name: str


# ===================================================================
# ENTITLEMENT
# ===================================================================
@bb_router.get("/entitlement")
async def get_entitlement(user: dict = Depends(get_current_user)):
    feats = await org_features(user["org_id"])
    return {"enabled": bool(feats.get("blackboard"))}


@bb_router.post("/entitlement")
async def set_entitlement(body: EntitlementUpdate, user: dict = Depends(require_role("admin"))):
    await db.organizations.update_one(
        {"org_id": user["org_id"]},
        {"$set": {"features.blackboard": body.enabled}},
    )
    return {"enabled": body.enabled}


# ===================================================================
# API KEYS (agent write-API credentials)
# ===================================================================
def _admin_bb():
    async def checker(user: dict = Depends(require_role("admin"))):
        feats = await org_features(user["org_id"])
        if not feats.get("blackboard"):
            raise HTTPException(402, "Enable Blackboard first.")
        return user
    return checker


@bb_router.get("/api-keys")
async def list_api_keys(user: dict = Depends(_admin_bb())):
    keys = await db.bb_api_keys.find(
        {"org_id": user["org_id"], "revoked": {"$ne": True}},
        {"_id": 0, "key_hash": 0},
    ).sort("created_at", -1).to_list(100)
    return keys


@bb_router.post("/api-keys")
async def create_api_key(body: ApiKeyCreate, user: dict = Depends(_admin_bb())):
    raw = "bbk_" + secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw.encode()).hexdigest()
    doc = {
        "key_id": uid("bbkey"),
        "org_id": user["org_id"],
        "name": body.name or "Agent key",
        "key_hash": key_hash,
        "prefix": raw[:12],
        "created_by": user.get("name"),
        "created_at": now_iso(),
        "last_used_at": None,
        "revoked": False,
    }
    await db.bb_api_keys.insert_one(dict(doc))
    out = clean(dict(doc))
    out.pop("key_hash", None)
    out["key"] = raw  # shown exactly once
    return out


@bb_router.delete("/api-keys/{key_id}")
async def revoke_api_key(key_id: str, user: dict = Depends(_admin_bb())):
    res = await db.bb_api_keys.update_one(
        {"org_id": user["org_id"], "key_id": key_id},
        {"$set": {"revoked": True, "revoked_at": now_iso()}},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Key not found")
    return {"ok": True}


# ===================================================================
# TASKS (UI / session-user path)
# ===================================================================
def _filter_for_queue(org_id: str, queue: str) -> dict:
    q = {"org_id": org_id}
    if queue == "open":
        q["flags.is_open"] = True
    elif queue == "ready":
        q["flags.ready"] = True
    elif queue == "with_context":
        q["flags.is_open"] = True
        q["flags.has_context"] = True
    elif queue == "missing_context":
        q["flags.missing_context"] = True
    elif queue == "missing_dod":
        q["flags.missing_dod"] = True
    elif queue == "done_missing_evidence":
        q["flags.missing_evidence"] = True
    elif queue == "done":
        q["status"] = "done"
    elif queue == "blocked":
        q["flags.is_blocked"] = True
        q["flags.is_open"] = True
    # "all" → no extra filter
    return q


@bb_router.get("/stats")
async def stats(user: dict = Depends(require_blackboard)):
    org_id = user["org_id"]
    base = {"org_id": org_id}
    out = {
        "total": await db.bb_tasks.count_documents(base),
        "open": await db.bb_tasks.count_documents({**base, "flags.is_open": True}),
        "ready": await db.bb_tasks.count_documents({**base, "flags.ready": True}),
        "blocked": await db.bb_tasks.count_documents({**base, "flags.is_blocked": True, "flags.is_open": True}),
        "missing_dod": await db.bb_tasks.count_documents({**base, "flags.missing_dod": True}),
        "missing_context": await db.bb_tasks.count_documents({**base, "flags.missing_context": True}),
        "done_missing_evidence": await db.bb_tasks.count_documents({**base, "flags.missing_evidence": True}),
        "done": await db.bb_tasks.count_documents({**base, "status": "done"}),
        "sessions_active": await db.bb_sessions.count_documents({**base, "status": "active"}),
    }
    return out


@bb_router.get("/tasks")
async def list_tasks(
    user: dict = Depends(require_blackboard),
    queue: str = Query("all"),
    q: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    owner: Optional[str] = Query(None),
    tool_id: Optional[str] = Query(None),
):
    org_id = user["org_id"]
    query = _filter_for_queue(org_id, queue)
    if status:
        query["status"] = status
    if priority:
        query["priority"] = priority
    if owner:
        query["owner_label"] = owner
    if tool_id:
        query["linked_tool_id"] = tool_id
    if q:
        safe = re_escape(q)
        query["$or"] = [
            {"title": {"$regex": safe, "$options": "i"}},
            {"description": {"$regex": safe, "$options": "i"}},
            {"task_id": {"$regex": safe, "$options": "i"}},
            {"owner_label": {"$regex": safe, "$options": "i"}},
        ]
    tasks = await db.bb_tasks.find(query, LIST_PROJECTION).sort("updated_at", -1).to_list(1000)
    return tasks


@bb_router.get("/search")
async def search_tasks(
    user: dict = Depends(require_blackboard),
    q: Optional[str] = Query(None),
    queue: str = Query("all"),
):
    """Machine-readable search/export surface (full task docs minus events)."""
    org_id = user["org_id"]
    query = _filter_for_queue(org_id, queue)
    if q:
        safe = re_escape(q)
        query["$or"] = [
            {"title": {"$regex": safe, "$options": "i"}},
            {"description": {"$regex": safe, "$options": "i"}},
            {"task_id": {"$regex": safe, "$options": "i"}},
        ]
    tasks = await db.bb_tasks.find(query, {"_id": 0}).sort("updated_at", -1).to_list(1000)
    return {"count": len(tasks), "query": {"q": q, "queue": queue}, "tasks": tasks}


@bb_router.get("/export/tasks.csv")
async def export_csv(user: dict = Depends(require_blackboard)):
    org_id = user["org_id"]
    tasks = await db.bb_tasks.find({"org_id": org_id}, {"_id": 0}).sort("task_id", 1).to_list(5000)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Task ID", "Title", "Status", "Priority", "Owner", "Outcome",
                "Acceptance (done/total)", "Checkpoints", "Open Signals",
                "Artifacts", "Linked Tool", "Result Hash", "Created", "Updated"])
    for t in tasks:
        c = t.get("counts", {})
        co = t.get("closeout") or {}
        w.writerow([
            t.get("task_id"), t.get("title"), t.get("status"), t.get("priority"),
            t.get("owner_label"), co.get("outcome", ""),
            f"{c.get('acceptance_done', 0)}/{c.get('acceptance', 0)}",
            c.get("checkpoints", 0), c.get("open_signals", 0), c.get("artifacts", 0),
            t.get("linked_tool_name") or "", co.get("result_hash", ""),
            t.get("created_at"), t.get("updated_at"),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=blackboard_tasks.csv"},
    )


@bb_router.post("/tasks")
async def create_task(body: TaskCreate, user: dict = Depends(require_blackboard)):
    task = await core_create_task(user["org_id"], actor_from_user(user), body.model_dump())
    return task


@bb_router.get("/tasks/{task_id}")
async def get_task(task_id: str, user: dict = Depends(require_blackboard)):
    task = await get_task_or_404(user["org_id"], task_id)
    events = await db.bb_events.find(
        {"org_id": user["org_id"], "task_id": task_id}, {"_id": 0}
    ).sort("ts", 1).to_list(1000)
    task["events"] = events
    return task


@bb_router.patch("/tasks/{task_id}/status")
async def update_status(task_id: str, body: StatusUpdate, user: dict = Depends(require_blackboard)):
    return await core_set_status(user["org_id"], actor_from_user(user), task_id, body.status, body.note)


@bb_router.put("/tasks/{task_id}/acceptance")
async def set_acceptance(task_id: str, body: AcceptanceUpdate, user: dict = Depends(require_blackboard)):
    return await core_set_acceptance(
        user["org_id"], actor_from_user(user), task_id,
        [c.model_dump() for c in body.criteria])


@bb_router.post("/tasks/{task_id}/checkpoints")
async def add_checkpoint(task_id: str, body: CheckpointCreate, user: dict = Depends(require_blackboard)):
    return await core_add_checkpoint(
        user["org_id"], actor_from_user(user), task_id, body.type, body.body, body.artifact_refs)


@bb_router.post("/tasks/{task_id}/signals")
async def add_signal(task_id: str, body: SignalCreate, user: dict = Depends(require_blackboard)):
    return await core_add_signal(user["org_id"], actor_from_user(user), task_id, body.type, body.body)


@bb_router.patch("/tasks/{task_id}/signals/{signal_id}")
async def resolve_signal(task_id: str, signal_id: str, body: SignalResolve,
                         user: dict = Depends(require_blackboard)):
    return await core_resolve_signal(
        user["org_id"], actor_from_user(user), task_id, signal_id, body.resolution)


@bb_router.post("/tasks/{task_id}/artifacts")
async def add_artifact(task_id: str, body: ArtifactCreate, user: dict = Depends(require_blackboard)):
    return await core_add_artifact(
        user["org_id"], actor_from_user(user), task_id, body.kind, body.ref, body.label)


@bb_router.post("/tasks/{task_id}/closeout")
async def closeout(task_id: str, body: CloseoutCreate, user: dict = Depends(require_blackboard)):
    return await core_closeout(
        user["org_id"], actor_from_user(user), task_id, body.result, body.outcome, body.evidence_refs)


@bb_router.get("/tasks/{task_id}/export")
async def export_task(task_id: str, user: dict = Depends(require_blackboard)):
    task = await get_task_or_404(user["org_id"], task_id)
    events = await db.bb_events.find(
        {"org_id": user["org_id"], "task_id": task_id}, {"_id": 0}
    ).sort("ts", 1).to_list(2000)
    task["events"] = events
    return Response(
        content=json.dumps(task, indent=2, default=str),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={task_id}.json"},
    )


# ---------------- Proof Desk: claim boundary, confidence, proof packet ----------------
@bb_router.put("/tasks/{task_id}/claim-boundary")
async def set_claim_boundary(task_id: str, body: ClaimBoundaryUpdate, user: dict = Depends(require_blackboard)):
    task = await get_task_or_404(user["org_id"], task_id)
    cb = {k: [str(x).strip() for x in getattr(body, k) if str(x).strip()] for k in CLAIM_KEYS}
    task["claim_boundary"] = cb
    await append_event(user["org_id"], "task", "task.claim_boundary_set",
                       actor_from_user(user), {"counts": {k: len(v) for k, v in cb.items()}}, task_id=task_id)
    return await save_task(task)


@bb_router.patch("/tasks/{task_id}/confidence")
async def set_confidence(task_id: str, body: ConfidenceSet, user: dict = Depends(require_blackboard)):
    if body.confidence not in CONFIDENCE_CLASSES and body.confidence != "auto":
        raise HTTPException(400, f"Invalid confidence. One of {CONFIDENCE_CLASSES} or 'auto'")
    task = await get_task_or_404(user["org_id"], task_id)
    overrides = task.get("confidence_overrides", {}) or {}
    if body.confidence == "auto":
        overrides.pop(body.item_id, None)
    else:
        overrides[body.item_id] = body.confidence
    task["confidence_overrides"] = overrides
    await append_event(user["org_id"], "task", "task.confidence_set",
                       actor_from_user(user), {"item_id": body.item_id, "confidence": body.confidence}, task_id=task_id)
    return await save_task(task)


@bb_router.get("/tasks/{task_id}/proof-packet")
async def proof_packet(task_id: str, user: dict = Depends(require_blackboard)):
    task = await get_task_or_404(user["org_id"], task_id)
    await record_access(user["org_id"], task_id, user, "view")
    return await build_proof_packet(user["org_id"], task)


@bb_router.get("/tasks/{task_id}/proof-packet.json")
async def proof_packet_json(task_id: str, user: dict = Depends(require_blackboard)):
    task = await get_task_or_404(user["org_id"], task_id)
    await record_access(user["org_id"], task_id, user, "export_json")
    packet, _ = await build_packet_v1(user["org_id"], task, packet_status="exported")
    return Response(
        content=json.dumps(packet, indent=2, default=str),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=proof_packet_{task_id}.json"},
    )


@bb_router.get("/tasks/{task_id}/proof-packet.pdf")
async def proof_packet_pdf_ep(task_id: str, user: dict = Depends(require_blackboard)):
    from proof_packet_pdf import build_proof_packet_pdf
    task = await get_task_or_404(user["org_id"], task_id)
    await record_access(user["org_id"], task_id, user, "export_pdf")
    packet = await build_proof_packet(user["org_id"], task)
    pdf = build_proof_packet_pdf(packet)
    return Response(
        content=pdf, media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=proof_packet_{task_id}.pdf"},
    )


# ---------------- IF-3857 contract surface ----------------
class ContractValidate(BaseModel):
    kind: str  # "event" | "packet"
    payload: dict


@bb_router.get("/tasks/{task_id}/events.v1")
async def events_v1(task_id: str, user: dict = Depends(require_blackboard)):
    """Serialize this task's append-only events to canonical event-envelope v1 and validate them."""
    task = await get_task_or_404(user["org_id"], task_id)
    events = await db.bb_events.find(
        {"org_id": user["org_id"], "task_id": task_id}, {"_id": 0}
    ).to_list(5000)
    events.sort(key=lambda e: (e.get("idx", 1_000_000), e.get("ts", "")))
    v1_events = serialize_chain_v1(user["org_id"], task, events)
    results = [gc.validate_payload("event", e) for e in v1_events]
    return {
        "schema_version": EVENT_SCHEMA_VERSION,
        "task_id": task_id,
        "count": len(v1_events),
        "all_valid": all(r["ok"] for r in results),
        "events": v1_events,
        "validation": results,
    }


@bb_router.get("/contracts/selftest")
async def contracts_selftest(user: dict = Depends(require_blackboard)):
    """Run the authoritative verifier's positive + negative contract checks."""
    return gc.run_smoke()


@bb_router.post("/contracts/validate")
async def contracts_validate(body: ContractValidate, user: dict = Depends(require_blackboard)):
    if body.kind not in ("event", "packet"):
        raise HTTPException(400, "kind must be 'event' or 'packet'")
    return gc.validate_payload(body.kind, body.payload)


# ===================================================================
# SESSIONS
# ===================================================================
@bb_router.post("/sessions")
async def create_session_ep(body: SessionCreate, user: dict = Depends(require_blackboard)):
    actor = actor_from_user(user)
    sess = {
        "session_id": uid("bbs"),
        "org_id": user["org_id"],
        "label": body.label or f"Session {datetime.now(timezone.utc).strftime('%b %d %H:%M')}",
        "agent": body.agent or user.get("name", "User"),
        "status": "active",
        "task_ids": [],
        "started_by": actor,
        "started_at": now_iso(),
        "ended_at": None,
        "last_activity": now_iso(),
    }
    await db.bb_sessions.insert_one(dict(sess))
    await append_event(user["org_id"], "session", "session.started", actor,
                       {"label": sess["label"]}, session_id=sess["session_id"])
    return clean(dict(sess))


@bb_router.get("/sessions")
async def list_sessions(user: dict = Depends(require_blackboard)):
    sessions = await db.bb_sessions.find(
        {"org_id": user["org_id"]}, {"_id": 0}
    ).sort("started_at", -1).to_list(500)
    return sessions


@bb_router.post("/sessions/{session_id}/end")
async def end_session(session_id: str, user: dict = Depends(require_blackboard)):
    res = await db.bb_sessions.update_one(
        {"org_id": user["org_id"], "session_id": session_id},
        {"$set": {"status": "ended", "ended_at": now_iso()}},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Session not found")
    await append_event(user["org_id"], "session", "session.ended",
                       actor_from_user(user), {}, session_id=session_id)
    return {"ok": True}


@bb_router.post("/tasks/{task_id}/bind-session")
async def bind_session(task_id: str, body: BindSession, user: dict = Depends(require_blackboard)):
    task = await get_task_or_404(user["org_id"], task_id)
    await _bind(user["org_id"], actor_from_user(user), task, body.session_id)
    return await save_task(task)


# ===================================================================
# AGENT INGEST API (X-API-Key header)
# ===================================================================
async def get_api_key_org(request: Request) -> dict:
    raw = request.headers.get("X-API-Key") or ""
    if not raw:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer bbk_"):
            raw = auth[7:]
    if not raw.startswith("bbk_"):
        raise HTTPException(401, "Missing or invalid API key")
    key_hash = hashlib.sha256(raw.encode()).hexdigest()
    key = await db.bb_api_keys.find_one({"key_hash": key_hash, "revoked": {"$ne": True}}, {"_id": 0})
    if not key:
        raise HTTPException(401, "Invalid API key")
    feats = await org_features(key["org_id"])
    if not feats.get("blackboard"):
        raise HTTPException(402, "Blackboard is not enabled for this organization")
    await db.bb_api_keys.update_one({"key_id": key["key_id"]}, {"$set": {"last_used_at": now_iso()}})
    return key


def agent_actor(key: dict, name: Optional[str] = None) -> dict:
    return {"type": "agent", "id": key["key_id"], "name": name or key.get("name", "agent")}


class IngestTaskCreate(TaskCreate):
    agent: Optional[str] = None
    agent_id: Optional[str] = None
    sid: Optional[str] = None
    principal_id: Optional[str] = None
    source_harness: Optional[str] = None
    idempotency_key: Optional[str] = None


class IngestCheckpoint(CheckpointCreate):
    agent: Optional[str] = None


class IngestSignal(SignalCreate):
    agent: Optional[str] = None


class IngestCloseout(CloseoutCreate):
    agent: Optional[str] = None


@bb_router.post("/ingest/tasks")
async def ingest_create_task(body: IngestTaskCreate, key: dict = Depends(get_api_key_org)):
    org_id = key["org_id"]
    if body.idempotency_key:
        prior = await db.bb_idempotency.find_one({"org_id": org_id, "key": body.idempotency_key}, {"_id": 0})
        if prior:
            return await get_task_or_404(org_id, prior["task_id"])
    payload = body.model_dump()
    payload.pop("idempotency_key", None)
    actor = agent_actor(key, payload.pop("agent", None))
    if body.agent_id:
        actor["agent_id"] = body.agent_id
    task = await core_create_task(org_id, actor, payload)
    if body.idempotency_key:
        await db.bb_idempotency.insert_one({
            "org_id": org_id, "key": body.idempotency_key,
            "task_id": task["task_id"], "ts": now_iso(),
        })
    return task


@bb_router.get("/ingest/tasks/{task_id}")
async def ingest_get_task(task_id: str, key: dict = Depends(get_api_key_org)):
    task = await get_task_or_404(key["org_id"], task_id)
    return task


@bb_router.post("/ingest/tasks/{task_id}/checkpoints")
async def ingest_checkpoint(task_id: str, body: IngestCheckpoint, key: dict = Depends(get_api_key_org)):
    return await core_add_checkpoint(
        key["org_id"], agent_actor(key, body.agent), task_id, body.type, body.body, body.artifact_refs)


@bb_router.post("/ingest/tasks/{task_id}/signals")
async def ingest_signal(task_id: str, body: IngestSignal, key: dict = Depends(get_api_key_org)):
    return await core_add_signal(key["org_id"], agent_actor(key, body.agent), task_id, body.type, body.body)


@bb_router.post("/ingest/tasks/{task_id}/closeout")
async def ingest_closeout(task_id: str, body: IngestCloseout, key: dict = Depends(get_api_key_org)):
    return await core_closeout(
        key["org_id"], agent_actor(key, body.agent), task_id, body.result, body.outcome, body.evidence_refs)


# ---------------- small util ----------------
def re_escape(s: str) -> str:
    import re
    return re.escape(s)
