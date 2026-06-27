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
        "ts": now_iso(),
    }
    await db.bb_events.insert_one(ev)
    return clean(dict(ev))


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


async def core_add_artifact(org_id, actor, task_id, kind, ref, label=""):
    task = await get_task_or_404(org_id, task_id)
    art = {
        "id": uid("art"),
        "kind": kind if kind in ARTIFACT_KINDS else "other",
        "ref": ref,
        "label": label or ref,
        "ts": now_iso(),
        "actor": actor,
    }
    task.setdefault("artifact_refs", []).append(art)
    await append_event(org_id, "task", "task.artifact_added", actor,
                       {"kind": art["kind"], "ref": ref}, task_id=task_id)
    return await save_task(task)


async def core_closeout(org_id, actor, task_id, result, outcome, evidence_refs=None):
    if outcome not in OUTCOMES:
        raise HTTPException(400, f"Invalid outcome. One of {OUTCOMES}")
    task = await get_task_or_404(org_id, task_id)
    evidence_refs = evidence_refs or []
    closed_at = now_iso()
    payload = {
        "task_id": task_id,
        "result": result,
        "outcome": outcome,
        "evidence_refs": evidence_refs,
        "acceptance_criteria": task.get("acceptance_criteria", []),
        "closed_at": closed_at,
    }
    result_hash = sha256_hex(payload)
    task["result"] = result
    task["status"] = "done"
    task["closeout"] = {
        "result": result,
        "outcome": outcome,
        "evidence_refs": evidence_refs,
        "result_hash": result_hash,
        "closed_by": actor,
        "closed_at": closed_at,
    }
    await append_event(org_id, "task", "task.closeout", actor,
                       {"outcome": outcome, "result_hash": result_hash}, task_id=task_id)
    return await save_task(task)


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


class IngestCheckpoint(CheckpointCreate):
    agent: Optional[str] = None


class IngestSignal(SignalCreate):
    agent: Optional[str] = None


class IngestCloseout(CloseoutCreate):
    agent: Optional[str] = None


@bb_router.post("/ingest/tasks")
async def ingest_create_task(body: IngestTaskCreate, key: dict = Depends(get_api_key_org)):
    payload = body.model_dump()
    return await core_create_task(key["org_id"], agent_actor(key, payload.pop("agent", None)), payload)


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
