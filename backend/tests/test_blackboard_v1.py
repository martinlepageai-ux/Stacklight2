"""
Backend tests for Prooflight / Blackboard IF-3857 v1 contract bundle (Phase 1).

Covers:
- Entitlement gating
- /contracts/selftest (5 checks)
- /tasks/{id}/proof-packet.json -> if.blackboard.proof_packet.v1 + verifier validate ok
- /tasks/{id}/events.v1 all_valid + event integrity fields
- Canonical confidence override + legacy rejection
- Fresh task (no evidence) still passes verifier
- Proof packet PDF
- Agent ingest regression + idempotency
- Regression: stats, list, create, claim-boundary

Run:
  pytest /app/backend/tests/test_blackboard_v1.py -v \
    --junitxml=/app/test_reports/pytest/pytest_results.xml
"""

import os
import re
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "http://localhost:8001").rstrip("/")
# Force localhost for backend testing (avoids preview latency, same code)
BASE_URL = "http://localhost:8001"

ADMIN_EMAIL = "blackboard_admin@example.com"
ADMIN_PASSWORD = "Test1234!"

SHA_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

CANONICAL_CLAIM_KEYS = {
    "verified", "claimed", "inferred", "stale",
    "missing", "blocked", "not_claimed",
}


# ---------- fixtures ----------

@pytest.fixture(scope="session")
def admin_token():
    s = requests.Session()
    # Ensure registered (idempotent)
    s.post(f"{BASE_URL}/api/auth/register", json={
        "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD,
        "name": "BB Admin", "org_name": "BB Test Org",
    }, timeout=15)
    r = s.post(f"{BASE_URL}/api/auth/login", json={
        "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD,
    }, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="session")
def client(admin_token):
    s = requests.Session()
    s.headers.update({
        "Authorization": f"Bearer {admin_token}",
        "Content-Type": "application/json",
    })
    # enable entitlement (idempotent)
    r = s.post(f"{BASE_URL}/api/blackboard/entitlement", json={"enabled": True}, timeout=15)
    assert r.status_code == 200, f"entitlement enable failed: {r.status_code} {r.text}"
    return s


# ---------- helpers ----------

def _create_task(client, title=None):
    title = title or f"TEST_bbv1_{uuid.uuid4().hex[:8]}"
    r = client.post(f"{BASE_URL}/api/blackboard/tasks", json={
        "title": title,
        "description": "v1 contract test task",
        "priority": "P2",
    }, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


def _add_full_evidence(client, task_id):
    # url artifact
    r = client.post(f"{BASE_URL}/api/blackboard/tasks/{task_id}/artifacts", json={
        "kind": "url", "ref": "https://example.com/spec", "label": "External spec",
    }, timeout=15)
    assert r.status_code == 200, r.text
    # commit artifact
    r = client.post(f"{BASE_URL}/api/blackboard/tasks/{task_id}/artifacts", json={
        "kind": "commit",
        "ref": "git+https://example.com/repo@abcdef123456",
        "label": "Implementation commit",
    }, timeout=15)
    assert r.status_code == 200, r.text
    # verification signal
    r = client.post(f"{BASE_URL}/api/blackboard/tasks/{task_id}/signals", json={
        "type": "verification",
        "body": "ci green",
    }, timeout=15)
    assert r.status_code == 200, r.text
    # closeout with evidence ref
    r = client.post(f"{BASE_URL}/api/blackboard/tasks/{task_id}/closeout", json={
        "result": "verified end-to-end",
        "outcome": "success",
        "evidence_refs": ["https://example.com/proof"],
    }, timeout=15)
    assert r.status_code == 200, r.text


# ---------- 1. Selftest ----------

class TestSelftest:
    def test_selftest_runs_and_passes(self, client):
        r = client.get(f"{BASE_URL}/api/blackboard/contracts/selftest", timeout=20)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("ok") is True, body
        checks = body.get("checks") or []
        assert len(checks) == 5, f"expected 5 checks, got {len(checks)}: {checks}"
        # 2 positive, 3 negative
        pos = [c for c in checks if c.get("expect") in ("ok", "valid", True, "pass", "positive")]
        # accept any shape: just count those marked passed
        passed = [c for c in checks if c.get("passed") is True or c.get("ok") is True]
        assert len(passed) == 5, f"not all 5 checks passed: {checks}"


# ---------- 2. Full evidence task -> v1 packet ----------

class TestProofPacketV1Full:
    @pytest.fixture(scope="class")
    def task(self, client):
        t = _create_task(client, "TEST_bbv1_full")
        _add_full_evidence(client, t["task_id"])
        return t

    def test_packet_schema_and_validator(self, client, task):
        r = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{task['task_id']}/proof-packet.json",
            timeout=20,
        )
        assert r.status_code == 200, r.text
        pkt = r.json()
        assert pkt.get("schema_version") == "if.blackboard.proof_packet.v1", pkt.get("schema_version")

        # Verify via /contracts/validate
        v = client.post(
            f"{BASE_URL}/api/blackboard/contracts/validate",
            json={"kind": "packet", "payload": pkt},
            timeout=20,
        )
        assert v.status_code == 200, v.text
        vbody = v.json()
        assert vbody.get("ok") is True, vbody
        errs = vbody.get("errors") or []
        assert errs == [], f"unexpected errors: {errs}"

    def test_packet_required_fields(self, client, task):
        pkt = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{task['task_id']}/proof-packet.json",
            timeout=20,
        ).json()

        # event_range
        er = pkt.get("event_range")
        assert er and "first_event_id" in er and "last_event_id" in er
        assert isinstance(er.get("event_count"), int) and er["event_count"] >= 1

        # hash_chain_root
        assert SHA_RE.match(pkt.get("hash_chain_root") or ""), pkt.get("hash_chain_root")

        # claim_boundary.summary with all 7 canonical keys
        summary = (pkt.get("claim_boundary") or {}).get("summary") or {}
        assert set(summary.keys()) == CANONICAL_CLAIM_KEYS, f"summary keys mismatch: {set(summary.keys())}"

        # redaction_manifest.manifest_sha256
        rm = pkt.get("redaction_manifest") or {}
        assert SHA_RE.match(rm.get("manifest_sha256") or ""), rm

        # non_claims includes semantic correctness
        nc = pkt.get("non_claims") or []
        assert isinstance(nc, list) and any("semantic correctness" in str(x).lower() for x in nc), nc

        # integrity.packet_sha256 + integrity_class
        integ = pkt.get("integrity") or {}
        assert SHA_RE.match(integ.get("packet_sha256") or ""), integ
        assert integ.get("integrity_class") == "hash_bound", integ


# ---------- 3. events.v1 ----------

class TestEventsV1:
    def test_events_all_valid(self, client):
        t = _create_task(client, "TEST_bbv1_events")
        _add_full_evidence(client, t["task_id"])
        r = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/events.v1",
            timeout=20,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("all_valid") is True, body
        assert body.get("count", 0) >= 1

        events = body.get("events") or []
        assert events, "no events returned"

        # Validate first via /contracts/validate
        first = events[0]
        # event_record may wrap event under 'event' or be flat - try both
        event_payload = first.get("event") if isinstance(first.get("event"), dict) else first
        v = client.post(
            f"{BASE_URL}/api/blackboard/contracts/validate",
            json={"kind": "event", "payload": event_payload},
            timeout=20,
        )
        assert v.status_code == 200
        assert v.json().get("ok") is True, v.json()

        # Integrity / transport / hash chain spot checks across all events
        prev_seen = None
        for idx, ev in enumerate(events):
            e = ev.get("event") if isinstance(ev.get("event"), dict) else ev
            ta = e.get("transport_attestation") or {}
            assert ta.get("origin_class") == "managed_edge", ta
            # transport_class is a top-level event field per v1 schema
            assert e.get("transport_class") == "https_api", e.get("transport_class")

            integ = e.get("integrity") or {}
            assert integ.get("integrity_class") == "hash_bound", integ

            ph = e.get("prev_hash")
            if idx == 0:
                assert ph is None, f"first event prev_hash should be null, got {ph}"
            else:
                assert ph is not None and SHA_RE.match(ph), f"prev_hash invalid at idx {idx}: {ph}"

            idem = e.get("idempotency_key") or ""
            assert len(idem) >= 16, f"idempotency_key too short: {idem!r}"


# ---------- 4. Canonical confidence ----------

class TestConfidenceCanonical:
    def test_canonical_accepted(self, client):
        t = _create_task(client, "TEST_bbv1_conf_ok")
        # Need an item_id to override - add an artifact first
        ra = client.post(f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/artifacts", json={
            "kind": "url", "ref": "https://example.com/ev", "label": "ev",
        }, timeout=15)
        assert ra.status_code == 200, ra.text
        # Find the artifact id from the updated task
        td = client.get(f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}", timeout=15).json()
        arts = td.get("artifact_refs") or td.get("artifacts") or []
        item_id = arts[0].get("id") if arts else "closeout-seal"
        r = client.patch(
            f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/confidence",
            json={"item_id": item_id, "confidence": "verified"},
            timeout=15,
        )
        assert r.status_code == 200, r.text

        # packet still validates
        pkt = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/proof-packet.json",
            timeout=15,
        ).json()
        v = client.post(
            f"{BASE_URL}/api/blackboard/contracts/validate",
            json={"kind": "packet", "payload": pkt},
            timeout=20,
        )
        assert v.status_code == 200
        assert v.json().get("ok") is True, v.json()

    def test_legacy_rejected(self, client):
        t = _create_task(client, "TEST_bbv1_conf_bad")
        r = client.patch(
            f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/confidence",
            json={"item_id": "closeout-seal", "confidence": "witnessed"},
            timeout=15,
        )
        assert r.status_code == 400, r.text


# ---------- 5. Fresh task (no evidence) ----------

class TestFreshTaskValid:
    def test_fresh_task_packet_valid(self, client):
        t = _create_task(client, "TEST_bbv1_fresh")
        pkt = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/proof-packet.json",
            timeout=15,
        ).json()
        assert pkt.get("schema_version") == "if.blackboard.proof_packet.v1"
        er = pkt.get("event_range") or {}
        assert er.get("event_count", 0) >= 1
        # evidence_refs may be []  -- ensure key exists or is allowed empty
        # closeout block (if present) evidence_refs should be []
        v = client.post(
            f"{BASE_URL}/api/blackboard/contracts/validate",
            json={"kind": "packet", "payload": pkt},
            timeout=20,
        )
        assert v.status_code == 200
        assert v.json().get("ok") is True, v.json()


# ---------- 6. Proof packet PDF ----------

class TestProofPacketPDF:
    def test_pdf_returned(self, client):
        t = _create_task(client, "TEST_bbv1_pdf")
        _add_full_evidence(client, t["task_id"])
        r = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/proof-packet.pdf",
            timeout=30,
        )
        assert r.status_code == 200, r.text[:200]
        ctype = r.headers.get("content-type", "")
        assert "application/pdf" in ctype, ctype
        assert r.content[:4] == b"%PDF", r.content[:20]


# ---------- 7. Agent ingest regression ----------

class TestAgentIngest:
    def test_ingest_idempotent_and_valid_packet(self, client):
        # create api key
        r = client.post(
            f"{BASE_URL}/api/blackboard/api-keys",
            json={"name": f"TEST_key_{uuid.uuid4().hex[:6]}"},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        key_body = r.json()
        raw_key = key_body.get("key") or key_body.get("api_key") or key_body.get("raw_key")
        assert raw_key, f"no raw key returned: {key_body}"

        idem = f"TEST_ingest_{uuid.uuid4().hex}"
        payload = {
            "idempotency_key": idem,
            "agent_id": "agent_test",
            "sid": "sid_test_001",
            "principal_id": "principal_test",
            "source_harness": "pytest-suite",
            "title": "TEST_ingest task",
            "description": "ingest regression",
        }
        headers = {"X-API-Key": raw_key, "Content-Type": "application/json"}
        r1 = requests.post(f"{BASE_URL}/api/blackboard/ingest/tasks",
                           json=payload, headers=headers, timeout=15)
        assert r1.status_code in (200, 201), r1.text
        task1 = r1.json()
        tid1 = task1.get("task_id") or task1.get("id")
        assert tid1

        # same idempotency_key -> same task
        r2 = requests.post(f"{BASE_URL}/api/blackboard/ingest/tasks",
                           json=payload, headers=headers, timeout=15)
        assert r2.status_code in (200, 201), r2.text
        task2 = r2.json()
        tid2 = task2.get("task_id") or task2.get("id")
        assert tid2 == tid1, f"idempotency broken: {tid1} != {tid2}"

        # proof packet passes verifier
        pkt = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{tid1}/proof-packet.json",
            timeout=15,
        ).json()
        v = client.post(
            f"{BASE_URL}/api/blackboard/contracts/validate",
            json={"kind": "packet", "payload": pkt},
            timeout=20,
        )
        assert v.status_code == 200
        assert v.json().get("ok") is True, v.json()

        # events.v1 all_valid
        ev = client.get(
            f"{BASE_URL}/api/blackboard/tasks/{tid1}/events.v1",
            timeout=15,
        ).json()
        assert ev.get("all_valid") is True, ev


# ---------- 8. Regression on existing endpoints ----------

class TestRegression:
    def test_stats(self, client):
        r = client.get(f"{BASE_URL}/api/blackboard/stats", timeout=15)
        assert r.status_code == 200, r.text

    def test_list_open(self, client):
        r = client.get(f"{BASE_URL}/api/blackboard/tasks?queue=open", timeout=15)
        assert r.status_code == 200, r.text

    def test_create_task(self, client):
        r = client.post(f"{BASE_URL}/api/blackboard/tasks", json={
            "title": f"TEST_bbv1_reg_{uuid.uuid4().hex[:6]}",
            "description": "regression",
            "priority": "P3",
        }, timeout=15)
        assert r.status_code == 200, r.text

    def test_claim_boundary_put(self, client):
        t = _create_task(client, "TEST_bbv1_cb")
        r = client.put(
            f"{BASE_URL}/api/blackboard/tasks/{t['task_id']}/claim-boundary",
            json={
                "verified": ["change applied"],
                "not_claimed": ["semantic correctness"],
            },
            timeout=15,
        )
        assert r.status_code == 200, r.text
