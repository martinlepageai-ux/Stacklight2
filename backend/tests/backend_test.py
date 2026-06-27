"""Stacklight backend regression tests.

Covers: auth (login/register/me), tools intake & risk tiering (Low/High/Prohibited),
approvals workflow, regulatory PATCH endpoints, vendors scorecard, incidents,
reviews, dashboard, regulatory posture, team invites, notifications, exports.
"""
import os
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://paid-feature-module.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "admin@stacklight.io"
ADMIN_PASSWORD = "Stacklight!2025"


# ---------------- Fixtures ----------------
@pytest.fixture(scope="session")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def admin_token(api):
    r = api.post(f"{BASE_URL}/api/auth/login",
                 json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    data = r.json()
    assert "token" in data and data["user"]["email"] == ADMIN_EMAIL
    return data["token"]


@pytest.fixture(scope="session")
def admin_client(api, admin_token):
    api.headers.update({"Authorization": f"Bearer {admin_token}"})
    return api


# ---------------- Auth tests ----------------
class TestAuth:
    def test_login_admin(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login",
                     json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        assert r.status_code == 200
        d = r.json()
        assert d["user"]["role"] == "admin"
        assert isinstance(d["token"], str) and len(d["token"]) > 20

    def test_login_invalid(self, api):
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": "wrong-password-xyz"})
        assert r.status_code in (401, 429)

    def test_me_with_bearer(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 200
        body = r.json()
        assert body["user"]["email"] == ADMIN_EMAIL
        assert body["organization"]["org_id"]

    def test_me_without_token(self):
        r = requests.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 401

    def test_register_new_org(self):
        suffix = uuid.uuid4().hex[:8]
        email = f"TEST_user_{suffix}@example.com"
        r = requests.post(f"{BASE_URL}/api/auth/register", json={
            "email": email, "password": "Sup3r$ecret!", "name": f"QA {suffix}",
            "org_name": f"TEST_Org_{suffix}",
        })
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["user"]["email"] == email.lower()
        assert d["user"]["role"] == "admin"
        token = d["token"]
        me = requests.get(f"{BASE_URL}/api/auth/me",
                          headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["organization"]["name"] == f"TEST_Org_{suffix}"


# ---------------- Tools / Risk tiering ----------------
LOW_TOOL = {
    "name": "TEST_LowTool",
    "vendor": "Acme",
    "business_unit": "Marketing",
    "use_case_category": "General productivity / content drafting",
    "data_inputs": ["Internal business data"],
    "decision_impact": "Assists humans (advisory)",
    "human_oversight_level": "All outputs reviewed by a human",
    "vendor_maturity": "Mature (SOC 2 Type II, signed DPA, security certs)",
    "description": "Low risk tool",
}

HIGH_TOOL = {
    "name": "TEST_HighTool",
    "vendor": "Acme Credit",
    "business_unit": "Lending",
    "use_case_category": "Credit / lending / creditworthiness decisions",
    "data_inputs": ["Financial account data", "Customer / Client PII (names, contacts)"],
    "decision_impact": "Automated decision with human override",
    "human_oversight_level": "Sample / periodic human review",
    "vendor_maturity": "Moderate (some certifications, standard terms)",
    "description": "High risk tool",
}

PROHIBITED_TOOL = {
    "name": "TEST_ProhibitedTool",
    "vendor": "Bad Vendor",
    "business_unit": "HR",
    "use_case_category": "Employment — hiring / promotion / evaluation",
    "data_inputs": ["Employee / HR records"],
    "decision_impact": "Fully automated decision (no human review)",
    "human_oversight_level": "No human review",
    "vendor_maturity": "Unknown / startup / no documentation",
    "prohibited_practices": ["Social scoring of individuals"],
    "description": "Prohibited",
}


class TestTools:
    def test_options_endpoint(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/options")
        assert r.status_code == 200
        opts = r.json()
        assert "data_types" in opts or "DATA_TYPES" in opts or isinstance(opts, dict)

    def test_create_low_tool_auto_approves(self, admin_client):
        r = admin_client.post(f"{BASE_URL}/api/tools",
                              json={**LOW_TOOL, "name": f"TEST_Low_{uuid.uuid4().hex[:6]}"})
        assert r.status_code == 200, r.text
        t = r.json()
        assert t["risk_tier"] == "Low", f"Expected Low, got {t['risk_tier']}"
        assert t["status"] == "approved"
        assert t["approval"]["decision"] == "auto-approved"
        assert t["next_review_at"] is not None
        # GET to verify persistence
        g = admin_client.get(f"{BASE_URL}/api/tools/{t['tool_id']}")
        assert g.status_code == 200
        assert g.json()["status"] == "approved"

    def test_create_high_tool_pending_review(self, admin_client):
        r = admin_client.post(f"{BASE_URL}/api/tools",
                              json={**HIGH_TOOL, "name": f"TEST_High_{uuid.uuid4().hex[:6]}"})
        assert r.status_code == 200, r.text
        t = r.json()
        assert t["risk_tier"] == "High", f"Expected High, got {t['risk_tier']}"
        assert t["status"] == "pending_review"
        eu = t["risk_assessment"]["regulatory"]["eu_ai_act"]
        assert eu["category"] == "High-risk (Annex III)", f"EU cat={eu}"

    def test_create_prohibited_tool_auto_declines(self, admin_client):
        r = admin_client.post(f"{BASE_URL}/api/tools",
                              json={**PROHIBITED_TOOL, "name": f"TEST_Prohib_{uuid.uuid4().hex[:6]}"})
        assert r.status_code == 200, r.text
        t = r.json()
        assert t["risk_tier"] == "Prohibited"
        assert t["status"] == "declined"
        assert t["approval"]["decision"] == "auto-declined"

    def test_list_tools(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/tools")
        assert r.status_code == 200
        tools = r.json()
        assert isinstance(tools, list)
        assert len(tools) > 0


# ---------------- Approval workflow ----------------
class TestApprovals:
    def test_approval_queue_and_decision(self, admin_client):
        # Create a fresh high-risk tool
        cr = admin_client.post(f"{BASE_URL}/api/tools",
                               json={**HIGH_TOOL, "name": f"TEST_HighApprove_{uuid.uuid4().hex[:6]}"})
        assert cr.status_code == 200
        tool_id = cr.json()["tool_id"]

        q = admin_client.get(f"{BASE_URL}/api/approvals")
        assert q.status_code == 200
        ids = [t["tool_id"] for t in q.json()]
        assert tool_id in ids, "newly created High tool should be in approval queue"

        # Approve with conditions
        d = admin_client.post(f"{BASE_URL}/api/approvals/{tool_id}/decision", json={
            "decision": "approve",
            "notes": "Conditional approval for QA",
            "conditions": ["Quarterly audit", "Human override mandatory"],
            "checklist": [],
        })
        assert d.status_code == 200, d.text
        approved = d.json()
        assert approved["status"] == "approved"
        assert approved["conditions"] == ["Quarterly audit", "Human override mandatory"]
        assert approved["next_review_at"] is not None

        # Tool should be removed from queue
        q2 = admin_client.get(f"{BASE_URL}/api/approvals")
        assert tool_id not in [t["tool_id"] for t in q2.json()]


# ---------------- Regulatory patches ----------------
class TestRegulatory:
    def test_patch_article_and_nist(self, admin_client):
        cr = admin_client.post(f"{BASE_URL}/api/tools",
                               json={**HIGH_TOOL, "name": f"TEST_Reg_{uuid.uuid4().hex[:6]}"})
        tool_id = cr.json()["tool_id"]

        r = admin_client.patch(f"{BASE_URL}/api/tools/{tool_id}/article",
                               json={"article_id": "art9", "documented": True})
        assert r.status_code == 200

        n = admin_client.patch(f"{BASE_URL}/api/tools/{tool_id}/nist",
                               json={"function": "Govern", "status": "documented"})
        assert n.status_code == 200

        g = admin_client.get(f"{BASE_URL}/api/tools/{tool_id}")
        reg = g.json()["risk_assessment"]["regulatory"]
        art9 = next((a for a in reg["eu_articles"] if a["id"] == "art9"), None)
        assert art9 and art9["documented"] is True
        govern = next((x for x in reg["nist"] if x["function"] == "Govern"), None)
        assert govern and govern["status"] == "documented"

    def test_regulatory_posture(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/regulatory/posture")
        assert r.status_code == 200
        p = r.json()
        for key in ("eu_counts", "high_risk_tools", "nist_counts", "sectoral", "total_in_scope"):
            assert key in p


# ---------------- Vendors ----------------
class TestVendors:
    def test_create_vendor_scorecard(self, admin_client):
        q = admin_client.get(f"{BASE_URL}/api/vendors/questions")
        assert q.status_code == 200
        questions = q.json()
        assert len(questions) == 12

        # Strong answers: highest-points option for each
        answers = {}
        for question in questions:
            top = max(question["options"], key=lambda o: o["points"])
            answers[question["id"]] = top["label"]

        r = admin_client.post(f"{BASE_URL}/api/vendors", json={
            "name": f"TEST_Vendor_{uuid.uuid4().hex[:6]}",
            "website": "https://example.com",
            "answers": answers, "notes": "QA test",
        })
        assert r.status_code == 200, r.text
        v = r.json()
        assert isinstance(v["score"], (int, float))
        assert 0 <= v["score"] <= 100
        assert v["rating"] in ("Strong", "Adequate", "Weak", "Inadequate")
        assert v["rating"] == "Strong"


# ---------------- Incidents ----------------
class TestIncidents:
    def test_log_and_respond_to_shadow_ai_incident(self, admin_client):
        r = admin_client.post(f"{BASE_URL}/api/incidents", json={
            "tool_id": None,
            "type": "Unregistered / shadow AI tool",
            "severity": "high",
            "title": "TEST_ShadowAI",
            "description": "Found unsanctioned tool",
        })
        assert r.status_code == 200, r.text
        inc = r.json()
        assert inc["status"] == "open"
        inc_id = inc["incident_id"]

        u = admin_client.patch(f"{BASE_URL}/api/incidents/{inc_id}", json={
            "action": "Notified affected team and removed access",
            "status": "investigating",
        })
        assert u.status_code == 200
        assert u.json()["status"] == "investigating"

        u2 = admin_client.patch(f"{BASE_URL}/api/incidents/{inc_id}", json={
            "action": "Closed after remediation",
            "status": "resolved",
        })
        assert u2.status_code == 200
        body = u2.json()
        assert body["status"] == "resolved"
        assert body["resolved_at"] is not None


# ---------------- Reviews ----------------
class TestReviews:
    def test_complete_review(self, admin_client):
        # Trigger creates a Low tool which schedules a review, then complete it
        cr = admin_client.post(f"{BASE_URL}/api/tools",
                               json={**LOW_TOOL, "name": f"TEST_Rev_{uuid.uuid4().hex[:6]}"})
        tool_id = cr.json()["tool_id"]
        reviews = admin_client.get(f"{BASE_URL}/api/reviews").json()
        tool_reviews = [r for r in reviews if r.get("tool_id") == tool_id and r["status"] == "scheduled"]
        assert tool_reviews, "Expected a scheduled review for newly approved tool"
        review_id = tool_reviews[0]["review_id"]

        c = admin_client.post(f"{BASE_URL}/api/reviews/{review_id}/complete", json={
            "still_in_use": True, "behaving_as_expected": True,
            "incidents_since_last_review": False, "vendor_changes": False, "notes": "All good",
        })
        assert c.status_code == 200

        tool = admin_client.get(f"{BASE_URL}/api/tools/{tool_id}").json()
        assert tool["last_reviewed_at"] is not None


# ---------------- Dashboard / Notifications / Exports ----------------
class TestDashboard:
    def test_dashboard(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/dashboard")
        assert r.status_code == 200
        d = r.json()
        for k in ("total", "approved", "pending", "tiers", "high_risk", "recent_events"):
            assert k in d
        assert d["total"] > 0


class TestNotifications:
    def test_list_and_mark_all_read(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/notifications")
        assert r.status_code == 200
        body = r.json()
        assert "items" in body and "unread" in body

        m = admin_client.post(f"{BASE_URL}/api/notifications/read-all")
        assert m.status_code == 200

        r2 = admin_client.get(f"{BASE_URL}/api/notifications").json()
        assert r2["unread"] == 0


class TestExports:
    def test_csv_export(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/export/csv")
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        assert b"Tool" in r.content

    def test_org_pdf_export(self, admin_client):
        r = admin_client.get(f"{BASE_URL}/api/export/pdf")
        assert r.status_code == 200
        assert r.headers.get("content-type", "").startswith("application/pdf")
        assert r.content[:4] == b"%PDF"

    def test_tool_pdf_export(self, admin_client):
        tools = admin_client.get(f"{BASE_URL}/api/tools").json()
        assert tools
        r = admin_client.get(f"{BASE_URL}/api/tools/{tools[0]['tool_id']}/export/pdf")
        assert r.status_code == 200
        assert r.content[:4] == b"%PDF"


# ---------------- Security fixes (iteration 2) ----------------
class TestSecurityFixes:
    """Regex ReDoS mitigation + multi-tenant isolation + Bearer-first auth."""

    def test_search_special_chars_no_crash(self, admin_client):
        """Pathological/regex-special search inputs must return 200 quickly."""
        payloads = ["(a+)+$", ".*", "[", "\\\\", "a" * 500, "(?:)", "((((((((((a))))))))))+"]
        for p in payloads:
            start = time.time()
            r = admin_client.get(f"{BASE_URL}/api/tools", params={"search": p}, timeout=15)
            elapsed = time.time() - start
            assert r.status_code == 200, f"search='{p[:30]}' failed: {r.status_code} {r.text[:200]}"
            assert isinstance(r.json(), list), f"search='{p[:30]}' did not return a list"
            assert elapsed < 5.0, f"search='{p[:30]}' took {elapsed:.2f}s (possible ReDoS)"

    def test_search_normal_substring_match(self, admin_client):
        """Normal substring search should still match tool names/vendors case-insensitively."""
        admin_client.post(f"{BASE_URL}/api/tools",
                          json={**LOW_TOOL, "name": "TEST_SearchableTool_Zebra"})
        r = admin_client.get(f"{BASE_URL}/api/tools", params={"search": "zebra"})
        assert r.status_code == 200
        names = [t["name"] for t in r.json()]
        assert any("Zebra" in n for n in names), f"Expected Zebra match in {names}"

    def test_bearer_token_works_without_cookie(self):
        """Auth: Bearer token in header should work even with no cookie present."""
        s = requests.Session()
        login = s.post(f"{BASE_URL}/api/auth/login",
                       json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        assert login.status_code == 200
        token = login.json()["token"]
        # Fresh request WITHOUT cookies, only Bearer header
        r = requests.get(f"{BASE_URL}/api/auth/me",
                         headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert r.json()["user"]["email"] == ADMIN_EMAIL
        assert r.json()["organization"]["org_id"]

    def test_multitenant_isolation_tool_get(self, admin_client):
        """A user in org A cannot read another org's tool by ID -> 404."""
        # Admin (org A) creates a tool
        cr = admin_client.post(f"{BASE_URL}/api/tools",
                               json={**LOW_TOOL, "name": f"TEST_OrgA_{uuid.uuid4().hex[:6]}"})
        assert cr.status_code == 200
        tool_id = cr.json()["tool_id"]

        # Register a new user in org B
        suffix = uuid.uuid4().hex[:8]
        reg = requests.post(f"{BASE_URL}/api/auth/register", json={
            "email": f"TEST_orgB_{suffix}@example.com",
            "password": "OrgB!Secret123",
            "name": f"OrgB User {suffix}",
            "org_name": f"TEST_OrgB_{suffix}",
        })
        assert reg.status_code == 200, reg.text
        org_b_token = reg.json()["token"]

        # Org B user attempts to fetch org A's tool
        r = requests.get(f"{BASE_URL}/api/tools/{tool_id}",
                         headers={"Authorization": f"Bearer {org_b_token}"})
        assert r.status_code == 404, (
            f"Cross-tenant access leaked! Got {r.status_code}: {r.text[:200]}")


# ---------------- Team & Org ----------------
class TestTeam:
    def test_invite_and_org_update(self, admin_client):
        suffix = uuid.uuid4().hex[:6]
        r = admin_client.post(f"{BASE_URL}/api/team/invite", json={
            "email": f"TEST_invitee_{suffix}@example.com", "role": "reviewer",
        })
        assert r.status_code == 200, r.text
        assert r.json()["token"]

        u = admin_client.patch(f"{BASE_URL}/api/organization", json={"review_frequency_days": 180})
        assert u.status_code == 200
        assert u.json()["review_frequency_days"] == 180

        # Reset to default
        admin_client.patch(f"{BASE_URL}/api/organization", json={"review_frequency_days": 365})


# ---------------- Setup flow (one-time first-run admin) ----------------
class TestSetupFlow:
    """GET /api/auth/setup-status and POST /api/auth/setup behavior when users exist."""

    def test_setup_status_returns_false_when_users_exist(self):
        r = requests.get(f"{BASE_URL}/api/auth/setup-status")
        assert r.status_code == 200
        body = r.json()
        assert body == {"setup_required": False}, f"Expected setup_required=False, got {body}"

    def test_setup_post_locked_when_users_exist(self):
        suffix = uuid.uuid4().hex[:8]
        payload = {
            "name": f"Setup Locked {suffix}",
            "email": f"TEST_setup_locked_{suffix}@example.com",
            "password": "Sup3r$ecret!",
            "org_name": f"TEST_SetupOrg_{suffix}",
        }
        r = requests.post(f"{BASE_URL}/api/auth/setup", json=payload)
        assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text[:200]}"
        detail = r.json().get("detail", "")
        assert "setup" in detail.lower() and "completed" in detail.lower(), (
            f"Unexpected detail: {detail}"
        )

        # Ensure no user was created for this email
        login = requests.post(f"{BASE_URL}/api/auth/login",
                              json={"email": payload["email"], "password": payload["password"]})
        assert login.status_code in (401, 429), (
            f"Setup-blocked email should not be able to log in; got {login.status_code}"
        )


# ---------------- Change Password (authenticated) ----------------
class TestChangePassword:
    """POST /api/auth/change-password: validation, session-revocation, login rotation.
    Uses a fresh throwaway user so admin@stacklight.io password is never touched."""

    @pytest.fixture(scope="class")
    def pw_user(self):
        suffix = uuid.uuid4().hex[:10]
        email = f"TEST_pwtest_{suffix}@example.com"
        pwd_a = "OldPass!Strong1"
        r = requests.post(f"{BASE_URL}/api/auth/register", json={
            "email": email, "password": pwd_a, "name": f"PW Test {suffix}",
            "org_name": f"TEST_PwOrg_{suffix}",
        })
        assert r.status_code == 200, r.text
        return {"email": email, "password": pwd_a, "token_a": r.json()["token"]}

    def test_a_wrong_current_password_returns_400(self, pw_user):
        r = requests.post(f"{BASE_URL}/api/auth/change-password",
                          headers={"Authorization": f"Bearer {pw_user['token_a']}"},
                          json={"current_password": "definitely-wrong", "new_password": "BrandNew!Pw1"})
        assert r.status_code == 400, r.text
        assert "incorrect" in r.json().get("detail", "").lower()

    def test_b_short_new_password_returns_400(self, pw_user):
        r = requests.post(f"{BASE_URL}/api/auth/change-password",
                          headers={"Authorization": f"Bearer {pw_user['token_a']}"},
                          json={"current_password": pw_user["password"], "new_password": "abc"})
        assert r.status_code == 400, r.text
        assert "6 characters" in r.json().get("detail", "")

    def test_c_new_equals_current_returns_400(self, pw_user):
        r = requests.post(f"{BASE_URL}/api/auth/change-password",
                          headers={"Authorization": f"Bearer {pw_user['token_a']}"},
                          json={"current_password": pw_user["password"], "new_password": pw_user["password"]})
        assert r.status_code == 400, r.text
        assert "different" in r.json().get("detail", "").lower()

    def test_d_session_revocation_and_password_rotation(self, pw_user):
        # Obtain a SECOND token (token_b) via a fresh login BEFORE the change.
        login_b = requests.post(f"{BASE_URL}/api/auth/login",
                                json={"email": pw_user["email"], "password": pw_user["password"]})
        assert login_b.status_code == 200, login_b.text
        token_b = login_b.json()["token"]

        # Both tokens must work before the change.
        for tok in (pw_user["token_a"], token_b):
            me = requests.get(f"{BASE_URL}/api/auth/me",
                              headers={"Authorization": f"Bearer {tok}"})
            assert me.status_code == 200, f"Pre-change /me failed for token: {me.status_code}"

        # Change password using token_a.
        new_pwd = "FreshPass!Strong2"
        c = requests.post(f"{BASE_URL}/api/auth/change-password",
                          headers={"Authorization": f"Bearer {pw_user['token_a']}"},
                          json={"current_password": pw_user["password"], "new_password": new_pwd})
        assert c.status_code == 200, c.text
        body = c.json()
        assert body.get("ok") is True

        # token_a (the one used for change) should still be valid.
        me_a = requests.get(f"{BASE_URL}/api/auth/me",
                            headers={"Authorization": f"Bearer {pw_user['token_a']}"})
        assert me_a.status_code == 200, f"Current session was unexpectedly revoked: {me_a.status_code}"

        # token_b (another prior session) must now be revoked.
        me_b = requests.get(f"{BASE_URL}/api/auth/me",
                            headers={"Authorization": f"Bearer {token_b}"})
        assert me_b.status_code == 401, f"Other session should be revoked, got {me_b.status_code}"

        # Login with OLD password -> 401.
        old_login = requests.post(f"{BASE_URL}/api/auth/login",
                                  json={"email": pw_user["email"], "password": pw_user["password"]})
        assert old_login.status_code == 401, f"Old password should be rejected, got {old_login.status_code}"

        # Login with NEW password -> 200.
        new_login = requests.post(f"{BASE_URL}/api/auth/login",
                                  json={"email": pw_user["email"], "password": new_pwd})
        assert new_login.status_code == 200, f"New password login failed: {new_login.status_code} {new_login.text}"
        assert new_login.json()["user"]["email"] == pw_user["email"].lower()


# ---------------- Per-account lockout (RUN LAST — uses disposable email) ----------------
class TestAccountLockout:
    """Per-account login lockout (IP-independent): 8 fails -> 9th = 429 + Retry-After."""

    def test_per_account_lockout_after_8_fails(self):
        throwaway = f"lock-test-{uuid.uuid4().hex[:10]}@example.com"
        # Send 8 wrong-password attempts: each should be 401 (invalid creds).
        for i in range(8):
            r = requests.post(f"{BASE_URL}/api/auth/login",
                              json={"email": throwaway, "password": f"wrong-{i}"})
            assert r.status_code == 401, (
                f"Attempt {i+1}: expected 401, got {r.status_code} {r.text[:120]}"
            )

        # 9th attempt should be locked out -> 429 with Retry-After header
        r9 = requests.post(f"{BASE_URL}/api/auth/login",
                           json={"email": throwaway, "password": "wrong-9"})
        assert r9.status_code == 429, f"Expected 429 on 9th, got {r9.status_code} {r9.text[:200]}"
        retry_after = r9.headers.get("Retry-After")
        assert retry_after is not None, "429 response missing Retry-After header"
        assert int(retry_after) > 0



# ---------------- Forgot / Reset Password ----------------
class TestForgotResetPassword:
    """POST /api/auth/forgot-password and POST /api/auth/reset-password.

    NOTE: Uses Mongo directly to fetch the reset token because we can't read mailboxes.
    Each sub-test uses a freshly-registered throwaway user (never admin@stacklight.io).
    """

    @classmethod
    def _mongo(cls):
        from pymongo import MongoClient
        return MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[
            os.environ.get("DB_NAME", "test_database")
        ]

    @classmethod
    def _register(cls):
        suffix = uuid.uuid4().hex[:10]
        email = f"TEST_reset_{suffix}@example.com"
        pwd = "Initial$Pwd1"
        r = requests.post(f"{BASE_URL}/api/auth/register", json={
            "email": email, "password": pwd, "name": f"Reset QA {suffix}",
            "org_name": f"TEST_ResetOrg_{suffix}",
        })
        assert r.status_code == 200, r.text
        return email, pwd, r.json()["token"]

    @classmethod
    def _latest_token_for(cls, email):
        coll = cls._mongo().password_reset_tokens
        rec = coll.find_one({"email": email.lower(), "used": False}, sort=[("created_at", -1)])
        assert rec is not None, f"No unused reset token found for {email}"
        return rec["token"]

    # --- forgot-password ---
    def test_forgot_password_existing_user_generic_200(self):
        email, _, _ = self._register()
        r = requests.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": email})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("ok") is True
        # Must be generic — never reveal account existence
        assert "If an account exists" in body.get("message", "")
        # Token row inserted
        rec = self._mongo().password_reset_tokens.find_one({"email": email.lower()})
        assert rec is not None
        assert rec["used"] is False
        assert rec.get("user_id")
        assert rec.get("expires_at") is not None

    def test_forgot_password_nonexistent_email_same_generic_200(self):
        bogus = f"TEST_nope_{uuid.uuid4().hex[:10]}@example.com"
        r = requests.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": bogus})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("ok") is True
        assert "If an account exists" in body.get("message", "")
        # No token row should exist for a non-user
        rec = self._mongo().password_reset_tokens.find_one({"email": bogus.lower()})
        assert rec is None

    # --- reset-password ---
    def test_reset_password_happy_path_and_old_pwd_revoked(self):
        email, old_pwd, _ = self._register()
        # Trigger forgot to mint token
        r = requests.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": email})
        assert r.status_code == 200
        token = self._latest_token_for(email)

        new_pwd = "NewSecret#9"
        r2 = requests.post(f"{BASE_URL}/api/auth/reset-password",
                           json={"token": token, "new_password": new_pwd})
        assert r2.status_code == 200, r2.text
        assert r2.json().get("ok") is True

        # Old password now fails
        r_old = requests.post(f"{BASE_URL}/api/auth/login",
                              json={"email": email, "password": old_pwd})
        assert r_old.status_code == 401

        # New password works
        r_new = requests.post(f"{BASE_URL}/api/auth/login",
                              json={"email": email, "password": new_pwd})
        assert r_new.status_code == 200, r_new.text

        # Token now marked used
        rec = self._mongo().password_reset_tokens.find_one({"token": token})
        assert rec["used"] is True

    def test_reset_password_token_reuse_400(self):
        email, _, _ = self._register()
        requests.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": email})
        token = self._latest_token_for(email)
        # First use OK
        r1 = requests.post(f"{BASE_URL}/api/auth/reset-password",
                           json={"token": token, "new_password": "FirstUse#1"})
        assert r1.status_code == 200
        # Reuse -> 400
        r2 = requests.post(f"{BASE_URL}/api/auth/reset-password",
                           json={"token": token, "new_password": "SecondUse#2"})
        assert r2.status_code == 400
        msg = (r2.json().get("detail") or "").lower()
        assert "invalid" in msg or "already" in msg

    def test_reset_password_bogus_token_400(self):
        r = requests.post(f"{BASE_URL}/api/auth/reset-password",
                          json={"token": f"bogus-{uuid.uuid4().hex}", "new_password": "Whatever#1"})
        assert r.status_code == 400

    def test_reset_password_short_password_400(self):
        email, _, _ = self._register()
        requests.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": email})
        token = self._latest_token_for(email)
        r = requests.post(f"{BASE_URL}/api/auth/reset-password",
                          json={"token": token, "new_password": "abc"})
        assert r.status_code == 400
        assert "6 characters" in (r.json().get("detail") or "")

    def test_reset_invalidates_existing_sessions(self):
        email, old_pwd, initial_token = self._register()
        # Verify the pre-existing session works
        me1 = requests.get(f"{BASE_URL}/api/auth/me",
                           headers={"Authorization": f"Bearer {initial_token}"})
        assert me1.status_code == 200

        # Forgot + Reset
        requests.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": email})
        token = self._latest_token_for(email)
        r = requests.post(f"{BASE_URL}/api/auth/reset-password",
                          json={"token": token, "new_password": "AfterReset#9"})
        assert r.status_code == 200

        # Pre-existing session must now be 401
        me2 = requests.get(f"{BASE_URL}/api/auth/me",
                           headers={"Authorization": f"Bearer {initial_token}"})
        assert me2.status_code == 401, f"Expected 401, got {me2.status_code} {me2.text[:120]}"
