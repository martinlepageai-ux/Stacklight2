import os
import csv
import io
import re
import uuid
import logging
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse, Response
from starlette.middleware.cors import CORSMiddleware

from database import db, ensure_indexes
from auth import auth_router, get_current_user
from models import (
    ToolCreate, ApprovalDecision, VendorCreate, IncidentCreate,
    IncidentResponseUpdate, ReviewComplete, InviteCreate, ArticleUpdate,
    NistUpdate, OrgUpdate,
)
from risk_engine import score_tool, score_vendor, intake_options, VENDOR_QUESTIONS
from pdf_export import tool_evidence_pdf, org_summary_pdf
from blackboard import bb_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("stacklight")

app = FastAPI(title="Stacklight API")
api = APIRouter(prefix="/api")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def gen_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def clean(doc):
    if doc:
        doc.pop("_id", None)
    return doc


async def log_event(org_id, tool_id, etype, description, actor):
    await db.events.insert_one({
        "event_id": gen_id("evt"),
        "org_id": org_id,
        "tool_id": tool_id,
        "type": etype,
        "description": description,
        "actor_name": (actor or {}).get("name", "System") if isinstance(actor, dict) else (actor or "System"),
        "created_at": now_iso(),
    })


async def notify(org_id, ntype, title, message, link=None, user_id=None):
    await db.notifications.insert_one({
        "notification_id": gen_id("ntf"),
        "org_id": org_id,
        "user_id": user_id,
        "type": ntype,
        "title": title,
        "message": message,
        "link": link,
        "read": False,
        "created_at": now_iso(),
    })


async def org_settings(org_id):
    org = await db.organizations.find_one({"org_id": org_id}, {"_id": 0})
    return org or {}


# ---------------- health & options ----------------
@api.get("/")
async def root():
    return {"message": "Stacklight API"}


@api.get("/options")
async def options(user: dict = Depends(get_current_user)):
    return intake_options()


# ---------------- Tools / Registry ----------------
@api.post("/tools")
async def create_tool(body: ToolCreate, user: dict = Depends(get_current_user)):
    org_id = user["org_id"]
    payload = body.model_dump()
    assessment = score_tool(payload)
    tier = assessment["tier"]

    tool_id = gen_id("tool")
    tool = {
        **payload,
        "tool_id": tool_id,
        "org_id": org_id,
        "risk_tier": tier,
        "risk_assessment": assessment,
        "conditions": [],
        "approval": None,
        "requesting_user_id": user["user_id"],
        "requesting_user_name": user["name"],
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "approved_at": None,
        "last_reviewed_at": None,
        "next_review_at": None,
    }

    settings = await org_settings(org_id)
    freq = settings.get("review_frequency_days", 365)

    if tier == "Low":
        tool["status"] = "approved"
        tool["approved_at"] = now_iso()
        tool["approval"] = {
            "decision": "auto-approved", "decided_by_name": "Stacklight (automatic)",
            "decided_at": now_iso(), "notes": "Low-risk tool auto-approved with logged acknowledgment.",
        }
        tool["next_review_at"] = (datetime.now(timezone.utc) + timedelta(days=freq)).isoformat()
    elif tier == "Prohibited":
        tool["status"] = "declined"
        tool["approval"] = {
            "decision": "auto-declined", "decided_by_name": "Stacklight (automatic)",
            "decided_at": now_iso(),
            "notes": "Tool maps to an EU AI Act Article 5 prohibited practice and is auto-declined. "
                     "Escalate to Legal if a documented exemption applies.",
        }
    else:  # Medium / High
        tool["status"] = "pending_review"
        tool["required_tier"] = tier

    await db.tools.insert_one(dict(tool))
    await log_event(org_id, tool_id, "registration",
                    f"Tool '{tool['name']}' registered and auto-scored {tier} risk.", user)

    if tier in ("Medium", "High"):
        await notify(org_id, "review_pending", "New approval pending",
                     f"'{tool['name']}' ({tier} risk) needs review.", f"/tools/{tool_id}")
    elif tier == "Low":
        await notify(org_id, "approved", "Tool auto-approved",
                     f"'{tool['name']}' was auto-approved (Low risk).", f"/tools/{tool_id}", user["user_id"])
    elif tier == "Prohibited":
        await notify(org_id, "declined", "Tool auto-declined",
                     f"'{tool['name']}' maps to a prohibited practice.", f"/tools/{tool_id}", user["user_id"])

    if tier == "Low":
        await db.reviews.insert_one({
            "review_id": gen_id("rev"), "org_id": org_id, "tool_id": tool_id,
            "tool_name": tool["name"], "due_date": tool["next_review_at"], "status": "scheduled",
            "created_at": now_iso(),
        })

    return clean(await db.tools.find_one({"tool_id": tool_id}, {"_id": 0}))


@api.get("/tools")
async def list_tools(user: dict = Depends(get_current_user),
                     status: str = Query(None), tier: str = Query(None),
                     business_unit: str = Query(None), search: str = Query(None)):
    q = {"org_id": user["org_id"]}
    if status:
        q["status"] = status
    if tier:
        q["risk_tier"] = tier
    if business_unit:
        q["business_unit"] = business_unit
    if search:
        safe = re.escape(search[:100])
        q["$or"] = [{"name": {"$regex": safe, "$options": "i"}},
                    {"vendor": {"$regex": safe, "$options": "i"}}]
    tools = await db.tools.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return tools


@api.get("/tools/{tool_id}")
async def get_tool(tool_id: str, user: dict = Depends(get_current_user)):
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": user["org_id"]}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")
    return tool


@api.get("/tools/{tool_id}/evidence")
async def tool_evidence(tool_id: str, user: dict = Depends(get_current_user)):
    org_id = user["org_id"]
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": org_id}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")
    events = await db.events.find({"tool_id": tool_id}, {"_id": 0}).sort("created_at", -1).to_list(500)
    incidents = await db.incidents.find({"tool_id": tool_id}, {"_id": 0}).sort("created_at", -1).to_list(200)
    reviews = await db.reviews.find({"tool_id": tool_id}, {"_id": 0}).sort("due_date", -1).to_list(200)
    return {"tool": tool, "events": events, "incidents": incidents, "reviews": reviews}


@api.patch("/tools/{tool_id}/article")
async def update_article(tool_id: str, body: ArticleUpdate, user: dict = Depends(get_current_user)):
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": user["org_id"]}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")
    articles = tool.get("risk_assessment", {}).get("regulatory", {}).get("eu_articles", [])
    label = None
    for a in articles:
        if a["id"] == body.article_id:
            a["documented"] = body.documented
            label = a["label"]
    await db.tools.update_one({"tool_id": tool_id},
                              {"$set": {"risk_assessment.regulatory.eu_articles": articles, "updated_at": now_iso()}})
    await log_event(user["org_id"], tool_id, "evidence",
                    f"{label} marked {'documented' if body.documented else 'outstanding'}.", user)
    return {"ok": True}


@api.patch("/tools/{tool_id}/nist")
async def update_nist(tool_id: str, body: NistUpdate, user: dict = Depends(get_current_user)):
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": user["org_id"]}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")
    nist = tool.get("risk_assessment", {}).get("regulatory", {}).get("nist", [])
    for n in nist:
        if n["function"] == body.function:
            n["status"] = body.status
    await db.tools.update_one({"tool_id": tool_id},
                              {"$set": {"risk_assessment.regulatory.nist": nist, "updated_at": now_iso()}})
    await log_event(user["org_id"], tool_id, "evidence",
                    f"NIST AI RMF '{body.function}' set to {body.status}.", user)
    return {"ok": True}


# ---------------- Approvals ----------------
@api.get("/approvals")
async def approvals_queue(user: dict = Depends(get_current_user)):
    tools = await db.tools.find(
        {"org_id": user["org_id"], "status": {"$in": ["pending_review", "changes_requested"]}},
        {"_id": 0}).sort("created_at", 1).to_list(500)
    return tools


@api.post("/approvals/{tool_id}/decision")
async def approval_decision(tool_id: str, body: ApprovalDecision, user: dict = Depends(get_current_user)):
    if user.get("role") not in ("admin", "compliance_manager", "reviewer"):
        raise HTTPException(403, "You do not have reviewer permissions")
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": user["org_id"]}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")

    settings = await org_settings(user["org_id"])
    freq = settings.get("review_frequency_days", 365)
    decision = body.decision
    approval = {
        "decision": decision, "decided_by_name": user["name"], "decided_by": user["user_id"],
        "decided_at": now_iso(), "notes": body.notes, "checklist": body.checklist,
    }
    update = {"approval": approval, "conditions": body.conditions, "updated_at": now_iso()}

    if decision == "approve":
        update["status"] = "approved"
        update["approved_at"] = now_iso()
        update["next_review_at"] = (datetime.now(timezone.utc) + timedelta(days=freq)).isoformat()
        await db.reviews.insert_one({
            "review_id": gen_id("rev"), "org_id": user["org_id"], "tool_id": tool_id,
            "tool_name": tool["name"], "due_date": update["next_review_at"], "status": "scheduled",
            "created_at": now_iso(),
        })
        msg = f"'{tool['name']}' was approved."
        ntype = "approved"
    elif decision == "decline":
        update["status"] = "declined"
        msg = f"'{tool['name']}' was declined."
        ntype = "declined"
    else:
        update["status"] = "changes_requested"
        msg = f"Changes requested on '{tool['name']}'."
        ntype = "changes_requested"

    await db.tools.update_one({"tool_id": tool_id}, {"$set": update})
    await log_event(user["org_id"], tool_id, "approval",
                    f"{decision.replace('_', ' ').title()} by {user['name']}."
                    + (f" Conditions: {len(body.conditions)}." if body.conditions else ""), user)
    await notify(user["org_id"], ntype, "Approval update", msg, f"/tools/{tool_id}",
                 tool.get("requesting_user_id"))
    return clean(await db.tools.find_one({"tool_id": tool_id}, {"_id": 0}))


@api.post("/tools/{tool_id}/suspend")
async def suspend_tool(tool_id: str, user: dict = Depends(get_current_user)):
    if user.get("role") not in ("admin", "compliance_manager", "reviewer"):
        raise HTTPException(403, "Insufficient permissions")
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": user["org_id"]}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")
    await db.tools.update_one({"tool_id": tool_id}, {"$set": {"status": "suspended", "updated_at": now_iso()}})
    await log_event(user["org_id"], tool_id, "status", f"Tool placed in provisional suspension.", user)
    return {"ok": True}


# ---------------- Vendors ----------------
@api.get("/vendors")
async def list_vendors(user: dict = Depends(get_current_user)):
    return await db.vendors.find({"org_id": user["org_id"]}, {"_id": 0}).sort("created_at", -1).to_list(500)


@api.get("/vendors/questions")
async def vendor_questions(user: dict = Depends(get_current_user)):
    return VENDOR_QUESTIONS


@api.post("/vendors")
async def create_vendor(body: VendorCreate, user: dict = Depends(get_current_user)):
    scored = score_vendor(body.answers)
    vendor = {
        "vendor_id": gen_id("ven"), "org_id": user["org_id"], "name": body.name,
        "website": body.website, "answers": body.answers, "notes": body.notes,
        "score": scored["score"], "rating": scored["rating"], "breakdown": scored["breakdown"],
        "created_at": now_iso(), "created_by_name": user["name"],
    }
    await db.vendors.insert_one(dict(vendor))
    return clean(await db.vendors.find_one({"vendor_id": vendor["vendor_id"]}, {"_id": 0}))


@api.get("/vendors/{vendor_id}")
async def get_vendor(vendor_id: str, user: dict = Depends(get_current_user)):
    v = await db.vendors.find_one({"vendor_id": vendor_id, "org_id": user["org_id"]}, {"_id": 0})
    if not v:
        raise HTTPException(404, "Vendor not found")
    return v


# ---------------- Incidents ----------------
@api.get("/incidents")
async def list_incidents(user: dict = Depends(get_current_user)):
    return await db.incidents.find({"org_id": user["org_id"]}, {"_id": 0}).sort("created_at", -1).to_list(500)


@api.post("/incidents")
async def create_incident(body: IncidentCreate, user: dict = Depends(get_current_user)):
    tool_name = None
    if body.tool_id:
        t = await db.tools.find_one({"tool_id": body.tool_id, "org_id": user["org_id"]}, {"_id": 0})
        tool_name = t["name"] if t else None
    incident = {
        "incident_id": gen_id("inc"), "org_id": user["org_id"], "tool_id": body.tool_id,
        "tool_name": tool_name, "type": body.type, "severity": body.severity,
        "title": body.title or body.type, "description": body.description, "status": "open",
        "responses": [], "reported_by_name": user["name"], "created_at": now_iso(), "resolved_at": None,
    }
    await db.incidents.insert_one(dict(incident))
    if body.tool_id:
        await log_event(user["org_id"], body.tool_id, "incident",
                        f"Incident logged: {incident['title']} [{body.severity}].", user)
    await notify(user["org_id"], "incident", "Incident logged",
                 f"{incident['title']} ({body.severity})", f"/incidents")
    return clean(await db.incidents.find_one({"incident_id": incident["incident_id"]}, {"_id": 0}))


@api.patch("/incidents/{incident_id}")
async def update_incident(incident_id: str, body: IncidentResponseUpdate, user: dict = Depends(get_current_user)):
    inc = await db.incidents.find_one({"incident_id": incident_id, "org_id": user["org_id"]}, {"_id": 0})
    if not inc:
        raise HTTPException(404, "Incident not found")
    response_entry = {"action": body.action, "by": user["name"], "at": now_iso()}
    update = {"status": body.status}
    if body.status == "resolved":
        update["resolved_at"] = now_iso()
    await db.incidents.update_one({"incident_id": incident_id},
                                  {"$push": {"responses": response_entry}, "$set": update})
    if inc.get("tool_id"):
        await log_event(user["org_id"], inc["tool_id"], "incident",
                        f"Incident response added ({body.status}): {body.action}", user)
    return clean(await db.incidents.find_one({"incident_id": incident_id}, {"_id": 0}))


# ---------------- Reviews ----------------
@api.get("/reviews")
async def list_reviews(user: dict = Depends(get_current_user)):
    reviews = await db.reviews.find({"org_id": user["org_id"]}, {"_id": 0}).sort("due_date", 1).to_list(1000)
    now = datetime.now(timezone.utc)
    for r in reviews:
        if r["status"] == "scheduled" and r.get("due_date"):
            try:
                if datetime.fromisoformat(r["due_date"]) < now:
                    r["status"] = "overdue"
            except Exception:
                pass
    return reviews


@api.post("/tools/{tool_id}/trigger-review")
async def trigger_review(tool_id: str, user: dict = Depends(get_current_user)):
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": user["org_id"]}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")
    review = {
        "review_id": gen_id("rev"), "org_id": user["org_id"], "tool_id": tool_id,
        "tool_name": tool["name"], "due_date": now_iso(), "status": "scheduled",
        "created_at": now_iso(),
    }
    await db.reviews.insert_one(dict(review))
    await log_event(user["org_id"], tool_id, "review", "Periodic review triggered.", user)
    await notify(user["org_id"], "review_due", "Review triggered",
                 f"A review for '{tool['name']}' was triggered.", f"/tools/{tool_id}")
    return clean(await db.reviews.find_one({"review_id": review["review_id"]}, {"_id": 0}))


@api.post("/reviews/{review_id}/complete")
async def complete_review(review_id: str, body: ReviewComplete, user: dict = Depends(get_current_user)):
    review = await db.reviews.find_one({"review_id": review_id, "org_id": user["org_id"]}, {"_id": 0})
    if not review:
        raise HTTPException(404, "Review not found")
    settings = await org_settings(user["org_id"])
    freq = settings.get("review_frequency_days", 365)
    await db.reviews.update_one({"review_id": review_id}, {"$set": {
        "status": "completed", "completed_at": now_iso(), "completed_by_name": user["name"],
        "responses": body.model_dump(),
    }})
    next_due = (datetime.now(timezone.utc) + timedelta(days=freq)).isoformat()
    await db.tools.update_one({"tool_id": review["tool_id"]},
                              {"$set": {"last_reviewed_at": now_iso(), "next_review_at": next_due}})
    await db.reviews.insert_one({
        "review_id": gen_id("rev"), "org_id": user["org_id"], "tool_id": review["tool_id"],
        "tool_name": review["tool_name"], "due_date": next_due, "status": "scheduled", "created_at": now_iso(),
    })
    await log_event(user["org_id"], review["tool_id"], "review",
                    f"Periodic review completed. Still in use: {body.still_in_use}.", user)
    return {"ok": True}


# ---------------- Dashboard ----------------
@api.get("/dashboard")
async def dashboard(user: dict = Depends(get_current_user)):
    org_id = user["org_id"]
    tools = await db.tools.find({"org_id": org_id}, {"_id": 0}).to_list(2000)
    now = datetime.now(timezone.utc)
    tiers = {"Low": 0, "Medium": 0, "High": 0, "Prohibited": 0}
    statuses = {}
    review_due = 0
    high_risk = 0
    for t in tools:
        tiers[t.get("risk_tier", "Low")] = tiers.get(t.get("risk_tier", "Low"), 0) + 1
        statuses[t.get("status")] = statuses.get(t.get("status"), 0) + 1
        if t.get("risk_assessment", {}).get("regulatory", {}).get("eu_ai_act", {}).get("category") == "High-risk (Annex III)":
            high_risk += 1
        nr = t.get("next_review_at")
        if nr:
            try:
                if datetime.fromisoformat(nr) < now:
                    review_due += 1
            except Exception:
                pass
    pending = statuses.get("pending_review", 0) + statuses.get("changes_requested", 0)
    open_incidents = await db.incidents.count_documents({"org_id": org_id, "status": {"$ne": "resolved"}})
    recent = await db.events.find({"org_id": org_id}, {"_id": 0}).sort("created_at", -1).to_list(8)
    return {
        "total": len(tools),
        "approved": statuses.get("approved", 0),
        "pending": pending,
        "declined": statuses.get("declined", 0),
        "suspended": statuses.get("suspended", 0),
        "tiers": tiers,
        "review_due": review_due,
        "high_risk": high_risk,
        "open_incidents": open_incidents,
        "recent_events": recent,
    }


# ---------------- Regulatory posture ----------------
@api.get("/regulatory/posture")
async def regulatory_posture(user: dict = Depends(get_current_user)):
    tools = await db.tools.find({"org_id": user["org_id"], "status": {"$ne": "declined"}}, {"_id": 0}).to_list(2000)
    eu_counts = {"Prohibited": 0, "High-risk (Annex III)": 0, "Limited risk (transparency)": 0, "Minimal risk": 0}
    art_docs = 0
    art_total = 0
    high_risk_tools = []
    nist_counts = {"documented": 0, "in_progress": 0, "outstanding": 0}
    sectoral = {"hipaa": 0, "ll144": 0, "financial_services": 0}
    for t in tools:
        reg = t.get("risk_assessment", {}).get("regulatory", {})
        cat = reg.get("eu_ai_act", {}).get("category", "Minimal risk")
        eu_counts[cat] = eu_counts.get(cat, 0) + 1
        if cat == "High-risk (Annex III)":
            arts = reg.get("eu_articles", [])
            docd = sum(1 for a in arts if a.get("documented"))
            art_docs += docd
            art_total += len(arts)
            high_risk_tools.append({
                "tool_id": t["tool_id"], "name": t["name"], "status": t.get("status"),
                "annex_area": reg.get("eu_ai_act", {}).get("annex_area"),
                "articles_documented": docd, "articles_total": len(arts),
            })
        for n in reg.get("nist", []):
            nist_counts[n.get("status", "outstanding")] = nist_counts.get(n.get("status", "outstanding"), 0) + 1
        sect = reg.get("sectoral", {})
        for k in sectoral:
            if sect.get(k):
                sectoral[k] += 1
    return {
        "eu_counts": eu_counts,
        "article_documented": art_docs,
        "article_total": art_total,
        "high_risk_tools": high_risk_tools,
        "nist_counts": nist_counts,
        "sectoral": sectoral,
        "total_in_scope": len(tools),
    }


# ---------------- Team / invites ----------------
@api.get("/team")
async def team(user: dict = Depends(get_current_user)):
    members = await db.users.find({"org_id": user["org_id"]}, {"_id": 0, "password_hash": 0}).to_list(500)
    invites = await db.invites.find({"org_id": user["org_id"], "status": "pending"}, {"_id": 0}).to_list(500)
    return {"members": members, "invites": invites}


@api.post("/team/invite")
async def invite(body: InviteCreate, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Only admins can invite team members")
    if body.role not in ("admin", "compliance_manager", "reviewer", "business_user"):
        raise HTTPException(400, "Invalid role")
    token = uuid.uuid4().hex
    inv = {
        "invite_id": gen_id("inv"), "org_id": user["org_id"], "email": body.email.lower(),
        "role": body.role, "token": token, "status": "pending",
        "invited_by_name": user["name"], "created_at": now_iso(),
    }
    await db.invites.insert_one(dict(inv))
    return clean(await db.invites.find_one({"invite_id": inv["invite_id"]}, {"_id": 0}))


@api.delete("/team/invite/{invite_id}")
async def cancel_invite(invite_id: str, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Only admins can manage invites")
    await db.invites.delete_one({"invite_id": invite_id, "org_id": user["org_id"]})
    return {"ok": True}


@api.patch("/organization")
async def update_org(body: OrgUpdate, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Only admins can update the organization")
    update = {k: v for k, v in body.model_dump().items() if v is not None}
    await db.organizations.update_one({"org_id": user["org_id"]}, {"$set": update})
    return clean(await db.organizations.find_one({"org_id": user["org_id"]}, {"_id": 0}))


# ---------------- Notifications ----------------
@api.get("/notifications")
async def get_notifications(user: dict = Depends(get_current_user)):
    items = await db.notifications.find(
        {"org_id": user["org_id"], "$or": [{"user_id": None}, {"user_id": user["user_id"]}]},
        {"_id": 0}).sort("created_at", -1).to_list(50)
    unread = sum(1 for i in items if not i.get("read"))
    return {"items": items, "unread": unread}


@api.post("/notifications/{notification_id}/read")
async def read_notification(notification_id: str, user: dict = Depends(get_current_user)):
    await db.notifications.update_one(
        {"notification_id": notification_id, "org_id": user["org_id"]}, {"$set": {"read": True}})
    return {"ok": True}


@api.post("/notifications/read-all")
async def read_all(user: dict = Depends(get_current_user)):
    await db.notifications.update_many(
        {"org_id": user["org_id"], "$or": [{"user_id": None}, {"user_id": user["user_id"]}]},
        {"$set": {"read": True}})
    return {"ok": True}


# ---------------- Exports ----------------
@api.get("/export/csv")
async def export_csv(user: dict = Depends(get_current_user)):
    tools = await db.tools.find({"org_id": user["org_id"]}, {"_id": 0}).to_list(2000)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Tool", "Vendor", "Risk Tier", "Status", "Business Unit", "Use Case",
                "EU AI Act", "HIPAA", "LL144", "Financial Services", "Registered", "Last Reviewed"])
    for t in tools:
        reg = t.get("risk_assessment", {}).get("regulatory", {})
        sect = reg.get("sectoral", {})
        w.writerow([
            t.get("name"), t.get("vendor"), t.get("risk_tier"), t.get("status"),
            t.get("business_unit"), t.get("use_case_category"),
            reg.get("eu_ai_act", {}).get("category"),
            "Yes" if sect.get("hipaa") else "No",
            "Yes" if sect.get("ll144") else "No",
            "Yes" if sect.get("financial_services") else "No",
            (t.get("created_at") or "")[:10], (t.get("last_reviewed_at") or "")[:10],
        ])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=stacklight_inventory.csv"})


@api.get("/export/pdf")
async def export_org_pdf(user: dict = Depends(get_current_user)):
    org = await org_settings(user["org_id"])
    tools = await db.tools.find({"org_id": user["org_id"]}, {"_id": 0}).sort("risk_tier", 1).to_list(2000)
    d = await dashboard(user)
    stats = {"total": d["total"], "approved": d["approved"], "pending": d["pending"],
             "declined": d["declined"], "review_due": d["review_due"], "high_risk": d["high_risk"]}
    pdf = org_summary_pdf(org, tools, stats)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=stacklight_governance_summary.pdf"})


@api.get("/tools/{tool_id}/export/pdf")
async def export_tool_pdf(tool_id: str, user: dict = Depends(get_current_user)):
    org = await org_settings(user["org_id"])
    tool = await db.tools.find_one({"tool_id": tool_id, "org_id": user["org_id"]}, {"_id": 0})
    if not tool:
        raise HTTPException(404, "Tool not found")
    events = await db.events.find({"tool_id": tool_id}, {"_id": 0}).sort("created_at", 1).to_list(500)
    incidents = await db.incidents.find({"tool_id": tool_id}, {"_id": 0}).to_list(200)
    reviews = await db.reviews.find({"tool_id": tool_id}, {"_id": 0}).sort("due_date", 1).to_list(200)
    pdf = tool_evidence_pdf(tool, org, events, incidents, reviews, tool.get("approval"))
    fname = f"evidence_{tool.get('name', 'tool').replace(' ', '_')}.pdf"
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename={fname}"})


# ---------------- app wiring ----------------
app.include_router(auth_router)
app.include_router(api)
app.include_router(bb_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("FRONTEND_URL") or "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    await ensure_indexes()
    logger.info("Stacklight API ready.")


@app.on_event("shutdown")
async def shutdown():
    from database import client
    client.close()
