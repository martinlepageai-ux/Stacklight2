import os
import uuid
import secrets
import bcrypt
import httpx
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Request, Response, HTTPException, Depends
from pydantic import BaseModel, EmailStr

from database import db

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_DAYS = 7
EMERGENT_SESSION_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"


# ---------- helpers ----------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(48)


async def create_session(user_id: str) -> str:
    token = new_session_token()
    await db.user_sessions.insert_one({
        "session_token": token,
        "user_id": user_id,
        "created_at": datetime.now(timezone.utc),
        "expires_at": datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS),
    })
    return token


def set_session_cookie(response: Response, token: str):
    response.set_cookie(
        key="session_token", value=token, httponly=True,
        secure=True, samesite="lax", max_age=SESSION_DAYS * 24 * 3600, path="/",
    )


def public_user(user: dict) -> dict:
    user = dict(user)
    user.pop("_id", None)
    user.pop("password_hash", None)
    return user


async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("Authorization", "")
    token = auth_header[7:] if auth_header.startswith("Bearer ") else None
    if not token:
        token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    session = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")

    expires_at = session["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Session expired")

    user = await db.users.find_one({"user_id": session["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return public_user(user)


def require_role(*roles):
    async def checker(user: dict = Depends(get_current_user)) -> dict:
        if roles and user.get("role") not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return checker


# ---------- request models ----------
class RegisterBody(BaseModel):
    email: EmailStr
    password: str
    name: str
    org_name: str | None = None
    invite_token: str | None = None


class LoginBody(BaseModel):
    email: EmailStr
    password: str


class SessionBody(BaseModel):
    session_id: str


# ---------- org bootstrap ----------
async def create_org(name: str) -> dict:
    org = {
        "org_id": f"org_{uuid.uuid4().hex[:12]}",
        "name": name,
        "industry": "Financial Services",
        "review_frequency_days": 365,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.organizations.insert_one(dict(org))
    return org


# ---------- endpoints ----------
@auth_router.post("/register")
async def register(body: RegisterBody, response: Response):
    email = body.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists")

    role = "admin"
    org_id = None
    if body.invite_token:
        invite = await db.invites.find_one({"token": body.invite_token, "status": "pending"}, {"_id": 0})
        if not invite:
            raise HTTPException(status_code=400, detail="Invalid or expired invite")
        if invite["email"].lower() != email:
            raise HTTPException(status_code=400, detail="This invite was issued to a different email address")
        org_id = invite["org_id"]
        role = invite["role"]
        await db.invites.update_one({"token": body.invite_token}, {"$set": {"status": "accepted"}})
    else:
        org = await create_org(body.org_name or f"{body.name}'s Organization")
        org_id = org["org_id"]

    user = {
        "user_id": f"user_{uuid.uuid4().hex[:12]}",
        "email": email,
        "name": body.name,
        "password_hash": hash_password(body.password),
        "org_id": org_id,
        "role": role,
        "auth_provider": "password",
        "picture": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.users.insert_one(dict(user))
    token = await create_session(user["user_id"])
    set_session_cookie(response, token)
    return {"user": public_user(user), "token": token}


@auth_router.post("/login")
async def login(body: LoginBody, request: Request, response: Response):
    email = body.email.lower().strip()
    ip = request.client.host if request.client else "unknown"
    identifier = f"{ip}:{email}"

    attempt = await db.login_attempts.find_one({"identifier": identifier})
    if attempt and attempt.get("count", 0) >= 5:
        locked_until = attempt.get("locked_until")
        if locked_until and datetime.fromisoformat(locked_until) > datetime.now(timezone.utc):
            raise HTTPException(status_code=429, detail="Too many failed attempts. Try again in 15 minutes.")

    user = await db.users.find_one({"email": email})
    if not user or not user.get("password_hash") or not verify_password(body.password, user["password_hash"]):
        await db.login_attempts.update_one(
            {"identifier": identifier},
            {"$inc": {"count": 1},
             "$set": {"locked_until": (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()}},
            upsert=True,
        )
        raise HTTPException(status_code=401, detail="Invalid email or password")

    await db.login_attempts.delete_one({"identifier": identifier})
    token = await create_session(user["user_id"])
    set_session_cookie(response, token)
    return {"user": public_user(user), "token": token}


@auth_router.post("/google/session")
async def google_session(body: SessionBody, response: Response):
    async with httpx.AsyncClient(timeout=15) as client_http:
        r = await client_http.get(EMERGENT_SESSION_URL, headers={"X-Session-ID": body.session_id})
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="Failed to verify Google session")
    data = r.json()
    email = data["email"].lower().strip()

    user = await db.users.find_one({"email": email}, {"_id": 0})
    if not user:
        org = await create_org(f"{data.get('name', 'New')}'s Organization")
        user = {
            "user_id": f"user_{uuid.uuid4().hex[:12]}",
            "email": email,
            "name": data.get("name", email.split("@")[0]),
            "password_hash": None,
            "org_id": org["org_id"],
            "role": "admin",
            "auth_provider": "google",
            "picture": data.get("picture"),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await db.users.insert_one(dict(user))
    else:
        await db.users.update_one({"email": email}, {"$set": {"picture": data.get("picture")}})
        user = await db.users.find_one({"email": email}, {"_id": 0})

    # Prefer the Emergent-issued session_token; persist it ourselves
    token = data.get("session_token") or new_session_token()
    await db.user_sessions.insert_one({
        "session_token": token,
        "user_id": user["user_id"],
        "created_at": datetime.now(timezone.utc),
        "expires_at": datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS),
    })
    set_session_cookie(response, token)
    return {"user": public_user(user), "token": token}


@auth_router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    org = await db.organizations.find_one({"org_id": user.get("org_id")}, {"_id": 0})
    return {"user": user, "organization": org}


@auth_router.post("/logout")
async def logout(request: Request, response: Response):
    token = request.cookies.get("session_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if token:
        await db.user_sessions.delete_one({"session_token": token})
    response.delete_cookie("session_token", path="/")
    return {"ok": True}


async def seed_admin():
    """Seed a starter admin ONLY if it does not already exist.
    Never force-resets an existing password (so a changed password persists across restarts).
    ADMIN_PASSWORD MUST be overridden with a strong, unique value in production."""
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@stacklight.io").lower()
    admin_password = os.environ.get("ADMIN_PASSWORD")
    if not admin_password:
        return
    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        org = await create_org("Meridian Regional Bank")
        await db.users.insert_one({
            "user_id": f"user_{uuid.uuid4().hex[:12]}",
            "email": admin_email,
            "name": "Compliance Admin",
            "password_hash": hash_password(admin_password),
            "org_id": org["org_id"],
            "role": "admin",
            "auth_provider": "password",
            "picture": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
