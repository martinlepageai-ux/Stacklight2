import os
import uuid
import secrets
import bcrypt
import httpx
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Request, Response, HTTPException, Depends
from pydantic import BaseModel, EmailStr

from database import db
from rate_limit import enforce_rate_limit
from email_service import send_email, reset_email_html

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_DAYS = 7
EMERGENT_SESSION_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"

# Auth abuse controls
AUTH_IP_LIMIT = 100         # max auth requests per IP per window (generous; defense-in-depth)
AUTH_IP_WINDOW = 300        # 5 minutes
REGISTER_IP_LIMIT = 30      # max new-account creations per IP per hour
REGISTER_IP_WINDOW = 3600
ACCOUNT_FAIL_LIMIT = 8      # failed logins per account (IP-independent) before lockout
ACCOUNT_LOCK_MINUTES = 15


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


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


class ChangePasswordBody(BaseModel):
    current_password: str | None = None
    new_password: str


class ForgotPasswordBody(BaseModel):
    email: EmailStr


class ResetPasswordBody(BaseModel):
    token: str
    new_password: str


# ---------- org bootstrap ----------
async def create_org(name: str) -> dict:
    org = {
        "org_id": f"org_{uuid.uuid4().hex[:12]}",
        "name": name,
        "industry": "Financial Services",
        "review_frequency_days": 365,
        "features": {"blackboard": False},
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.organizations.insert_one(dict(org))
    return org


# ---------- endpoints ----------
@auth_router.post("/register")
async def register(body: RegisterBody, request: Request, response: Response):
    ip = client_ip(request)
    await enforce_rate_limit(f"auth_ip:{ip}", AUTH_IP_LIMIT, AUTH_IP_WINDOW)
    if not body.invite_token:
        await enforce_rate_limit(f"register_ip:{ip}", REGISTER_IP_LIMIT, REGISTER_IP_WINDOW)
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
    ip = client_ip(request)
    now = datetime.now(timezone.utc)

    # Per-IP request throttle (mitigates distributed flooding / credential stuffing volume)
    await enforce_rate_limit(f"auth_ip:{ip}", AUTH_IP_LIMIT, AUTH_IP_WINDOW)

    # Per-account lockout, independent of IP (cannot be bypassed by rotating IPs)
    acct_key = f"acct:{email}"
    attempt = await db.login_attempts.find_one({"identifier": acct_key})
    if attempt and attempt.get("count", 0) >= ACCOUNT_FAIL_LIMIT:
        locked_until = attempt.get("locked_until")
        if locked_until and datetime.fromisoformat(locked_until) > now:
            retry = max(int((datetime.fromisoformat(locked_until) - now).total_seconds()), 1)
            raise HTTPException(
                status_code=429,
                detail="This account is temporarily locked due to repeated failed logins. Try again later.",
                headers={"Retry-After": str(retry)},
            )

    user = await db.users.find_one({"email": email})
    if not user or not user.get("password_hash") or not verify_password(body.password, user["password_hash"]):
        await db.login_attempts.update_one(
            {"identifier": acct_key},
            {"$inc": {"count": 1},
             "$set": {"locked_until": (now + timedelta(minutes=ACCOUNT_LOCK_MINUTES)).isoformat()}},
            upsert=True,
        )
        raise HTTPException(status_code=401, detail="Invalid email or password")

    await db.login_attempts.delete_one({"identifier": acct_key})
    token = await create_session(user["user_id"])
    set_session_cookie(response, token)
    return {"user": public_user(user), "token": token}


@auth_router.post("/google/session")
async def google_session(body: SessionBody, request: Request, response: Response):
    await enforce_rate_limit(f"auth_ip:{client_ip(request)}", AUTH_IP_LIMIT, AUTH_IP_WINDOW)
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


@auth_router.post("/change-password")
async def change_password(body: ChangePasswordBody, request: Request,
                          user: dict = Depends(get_current_user)):
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")

    full = await db.users.find_one({"user_id": user["user_id"]})
    if not full:
        raise HTTPException(status_code=404, detail="User not found")

    has_password = bool(full.get("password_hash"))
    if has_password:
        if not body.current_password or not verify_password(body.current_password, full["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        if verify_password(body.new_password, full["password_hash"]):
            raise HTTPException(status_code=400, detail="New password must be different from the current password.")

    # Read the active session token so we can keep this session and revoke all others
    current_token = request.cookies.get("session_token")
    if not current_token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            current_token = auth_header[7:]

    await db.users.update_one(
        {"user_id": user["user_id"]},
        {"$set": {"password_hash": hash_password(body.new_password), "auth_provider": "password"}},
    )
    # Invalidate every other session for this user (current session stays valid)
    await db.user_sessions.delete_many(
        {"user_id": user["user_id"], "session_token": {"$ne": current_token}}
    )
    return {"ok": True, "password_set": not has_password}


# ---------- forgot / reset password ----------
@auth_router.post("/forgot-password")
async def forgot_password(body: ForgotPasswordBody, request: Request):
    ip = client_ip(request)
    await enforce_rate_limit(f"auth_ip:{ip}", AUTH_IP_LIMIT, AUTH_IP_WINDOW)
    email = body.email.lower().strip()
    await enforce_rate_limit(f"forgot:{email}", 3, 900)  # max 3 reset emails / 15 min per email

    user = await db.users.find_one({"email": email})
    if user:
        token = secrets.token_urlsafe(32)
        await db.password_reset_tokens.insert_one({
            "token": token,
            "user_id": user["user_id"],
            "email": email,
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
            "used": False,
            "created_at": datetime.now(timezone.utc),
        })
        frontend = os.environ.get("FRONTEND_URL", "").rstrip("/")
        link = f"{frontend}/reset-password?token={token}"
        await send_email(email, "Reset your Stacklight password",
                         reset_email_html(user.get("name", "there"), link))

    # Generic response — never reveal whether an account exists (anti-enumeration)
    return {"ok": True, "message": "If an account exists for that email, a reset link has been sent."}


@auth_router.post("/reset-password")
async def reset_password(body: ResetPasswordBody, request: Request):
    await enforce_rate_limit(f"auth_ip:{client_ip(request)}", AUTH_IP_LIMIT, AUTH_IP_WINDOW)
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")

    rec = await db.password_reset_tokens.find_one({"token": body.token})
    if not rec or rec.get("used"):
        raise HTTPException(status_code=400, detail="This reset link is invalid or has already been used.")
    expires_at = rec["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This reset link has expired. Please request a new one.")

    await db.users.update_one(
        {"user_id": rec["user_id"]},
        {"$set": {"password_hash": hash_password(body.new_password), "auth_provider": "password"}},
    )
    await db.password_reset_tokens.update_one({"token": body.token}, {"$set": {"used": True}})
    # Force re-login everywhere and clear any account lockout
    await db.user_sessions.delete_many({"user_id": rec["user_id"]})
    await db.login_attempts.delete_one({"identifier": f"acct:{rec['email']}"})
    return {"ok": True}


# ---------- one-time first-run setup ----------
@auth_router.get("/setup-status")
async def setup_status():
    count = await db.users.count_documents({})
    return {"setup_required": count == 0}


@auth_router.post("/setup")
async def setup(body: RegisterBody, request: Request, response: Response):
    await enforce_rate_limit(f"auth_ip:{client_ip(request)}", AUTH_IP_LIMIT, AUTH_IP_WINDOW)
    # Permanently locks once any user exists — no shipped default credentials.
    if await db.users.count_documents({}) > 0:
        raise HTTPException(status_code=403, detail="Initial setup has already been completed.")

    email = body.email.lower().strip()
    org = await create_org(body.org_name or f"{body.name}'s Organization")
    user = {
        "user_id": f"user_{uuid.uuid4().hex[:12]}",
        "email": email,
        "name": body.name,
        "password_hash": hash_password(body.password),
        "org_id": org["org_id"],
        "role": "admin",
        "auth_provider": "password",
        "picture": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        await db.users.insert_one(dict(user))
    except Exception:
        # Unique index on email guards against a setup race
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    token = await create_session(user["user_id"])
    set_session_cookie(response, token)
    return {"user": public_user(user), "token": token}
