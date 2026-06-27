#!/usr/bin/env python3
"""
Test suite for if.rook harness alignment (specs 5001/5002).
Tests canonical proof-packet shape, 6 confidence classes, access log, and agent ingest idempotency+harness fields.
"""
import requests
import json
import sys

# Base URL from frontend/.env
BASE_URL = "https://d8001967-9d61-45a1-b25a-ee810f673cc6.preview.emergentagent.com/api"

# Test credentials
ADMIN_EMAIL = "blackboard_admin@example.com"
ADMIN_PASSWORD = "Test1234!"

# Global state
token = None
task_id = None
api_key = None

def log(msg):
    print(f"[TEST] {msg}")

def fail(msg):
    print(f"[FAIL] {msg}")
    sys.exit(1)

def auth_headers():
    return {"Authorization": f"Bearer {token}"}

def setup():
    """Setup: Login admin and enable entitlement."""
    global token
    log("=== SETUP: Login Admin ===")
    
    # Login
    resp = requests.post(f"{BASE_URL}/auth/login", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD
    })
    if resp.status_code != 200:
        fail(f"Login failed: {resp.status_code} {resp.text}")
    
    token = resp.json().get("token")
    if not token:
        fail("No token received")
    log(f"✓ Logged in as {ADMIN_EMAIL}")
    
    # Enable entitlement (may already be enabled)
    resp = requests.post(f"{BASE_URL}/blackboard/entitlement", 
                        json={"enabled": True}, 
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Failed to enable entitlement: {resp.status_code} {resp.text}")
    log("✓ Blackboard entitlement enabled")

def test_1_canonical_confidence_classes():
    """
    TEST AREA 1: CANONICAL CONFIDENCE CLASSES (6, snake_case)
    - Create task with evidence (verification signal, file artifact, url artifact, closeout with refs)
    - Verify auto-confidence rules:
      * file artifact -> "operator_recorded"
      * url artifact -> "witnessed"
      * closeout_ref "https://e/1" -> "witnessed"
      * closeout_ref "plain note" -> "inferred"
      * closeout seal -> "replay_verified" (resolved verification signal present)
    - Verify confidence_summary has exactly 6 keys: replay_verified, signed_only, witnessed, operator_recorded, inferred, not_claimed
    - Test override: PATCH with valid confidence -> 200
    - Test invalid override: PATCH with "replay-verified" (hyphen) -> 400
    - Test override to "signed_only" -> 200
    - Test clear override with "auto"
    """
    global task_id
    log("\n" + "="*60)
    log("TEST AREA 1: CANONICAL CONFIDENCE CLASSES (6, snake_case)")
    log("="*60)
    
    # Create task
    log("--- Creating task ---")
    resp = requests.post(f"{BASE_URL}/blackboard/tasks", 
                        json={
                            "title": "Harness alignment check",
                            "priority": "high",
                            "owner_label": "martin",
                            "acceptance_criteria": ["a"]
                        },
                        headers=auth_headers())
    
    if resp.status_code != 200:
        fail(f"Task creation failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    task_id = data.get("task_id")
    if not task_id or not task_id.startswith("BB-"):
        fail(f"Invalid task_id: {task_id}")
    log(f"✓ Created task: {task_id}")
    
    # Add verification signal (auto-resolves)
    log("--- Adding verification signal ---")
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/signals",
                        json={"type": "verification", "body": "v"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Verification signal failed: {resp.status_code} {resp.text}")
    
    # Get signal_id and resolve it
    task_data = resp.json()
    signals = task_data.get("signals", [])
    signal_id = signals[-1]["id"] if signals else None
    if signal_id:
        resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/signals/{signal_id}",
                            json={"resolution": "verified"},
                            headers=auth_headers())
        if resp.status_code != 200:
            fail(f"Signal resolution failed: {resp.status_code} {resp.text}")
    log("✓ Added and resolved verification signal")
    
    # Add file artifact
    log("--- Adding file artifact ---")
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/artifacts",
                        json={"kind": "file", "ref": "/tmp/out.log", "label": "log"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"File artifact failed: {resp.status_code} {resp.text}")
    
    task_data = resp.json()
    artifacts = task_data.get("artifact_refs", [])
    file_artifact_id = artifacts[-1]["id"] if artifacts else None
    log(f"✓ Added file artifact, id: {file_artifact_id}")
    
    # Add url artifact
    log("--- Adding url artifact ---")
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/artifacts",
                        json={"kind": "url", "ref": "https://ci/9", "label": "CI"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"URL artifact failed: {resp.status_code} {resp.text}")
    log("✓ Added url artifact")
    
    # Add closeout with evidence_refs
    log("--- Adding closeout ---")
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/closeout",
                        json={
                            "result": "ok",
                            "outcome": "success",
                            "evidence_refs": ["https://e/1", "plain note"]
                        },
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Closeout failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    result_hash = data.get("closeout", {}).get("result_hash")
    if not result_hash or len(result_hash) != 64:
        fail(f"Invalid result_hash: {result_hash}")
    log(f"✓ Added closeout, result_hash: {result_hash[:16]}...")
    
    # Get proof packet and verify confidence classes
    log("\n--- Verifying auto-confidence rules ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Proof packet failed: {resp.status_code} {resp.text}")
    
    packet = resp.json()
    evidence = packet.get("evidence", [])
    confidence_summary = packet.get("confidence_summary", {})
    
    log(f"Evidence items: {len(evidence)}")
    log(f"Confidence summary: {confidence_summary}")
    
    # Verify confidence_summary has exactly 6 keys (snake_case)
    expected_keys = ["replay_verified", "signed_only", "witnessed", "operator_recorded", "inferred", "not_claimed"]
    actual_keys = sorted(confidence_summary.keys())
    if actual_keys != sorted(expected_keys):
        fail(f"confidence_summary keys mismatch. Expected {expected_keys}, got {actual_keys}")
    log(f"✓ confidence_summary has exactly 6 canonical keys (snake_case)")
    
    # Verify auto-confidence for each evidence item
    file_artifact = None
    url_artifact = None
    closeout_seal = None
    closeout_refs = []
    
    for item in evidence:
        source = item.get("source")
        auto = item.get("auto_confidence")
        conf = item.get("confidence")
        
        if source == "artifact":
            kind = item.get("kind")
            if kind == "file":
                file_artifact = item
                if auto != "operator_recorded":
                    fail(f"File artifact auto_confidence should be 'operator_recorded', got: {auto}")
                log(f"✓ File artifact auto_confidence: operator_recorded")
            elif kind == "url":
                url_artifact = item
                if auto != "witnessed":
                    fail(f"URL artifact auto_confidence should be 'witnessed', got: {auto}")
                log(f"✓ URL artifact auto_confidence: witnessed")
        
        elif source == "closeout_ref":
            closeout_refs.append(item)
            ref = item.get("ref", "")
            if ref.startswith("http"):
                if auto != "witnessed":
                    fail(f"Closeout ref '{ref}' should be 'witnessed', got: {auto}")
                log(f"✓ Closeout ref '{ref}' auto_confidence: witnessed")
            else:
                if auto != "inferred":
                    fail(f"Closeout ref '{ref}' should be 'inferred', got: {auto}")
                log(f"✓ Closeout ref '{ref}' auto_confidence: inferred")
        
        elif source == "closeout_seal":
            closeout_seal = item
            if auto != "replay_verified":
                fail(f"Closeout seal auto_confidence should be 'replay_verified', got: {auto}")
            log(f"✓ Closeout seal auto_confidence: replay_verified (resolved verification signal present)")
    
    if not file_artifact:
        fail("File artifact not found in evidence")
    if not url_artifact:
        fail("URL artifact not found in evidence")
    if not closeout_seal:
        fail("Closeout seal not found in evidence")
    if len(closeout_refs) != 2:
        fail(f"Expected 2 closeout_refs, got {len(closeout_refs)}")
    
    # Test override: valid confidence
    log("\n--- Testing confidence override (valid) ---")
    resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/confidence",
                         json={"item_id": file_artifact_id, "confidence": "operator_recorded"},
                         headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Valid confidence override failed: {resp.status_code} {resp.text}")
    log("✓ Valid confidence override (operator_recorded) -> 200")
    
    # Test invalid override: hyphenated confidence (should be 400)
    log("\n--- Testing invalid confidence override (hyphen) ---")
    resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/confidence",
                         json={"item_id": "closeout", "confidence": "replay-verified"},
                         headers=auth_headers())
    if resp.status_code != 400:
        fail(f"Invalid confidence (hyphen) should return 400, got: {resp.status_code}")
    log("✓ Invalid confidence 'replay-verified' (hyphen) -> 400")
    
    # Test override to signed_only
    log("\n--- Testing confidence override to signed_only ---")
    resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/confidence",
                         json={"item_id": "closeout", "confidence": "signed_only"},
                         headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Override to signed_only failed: {resp.status_code} {resp.text}")
    log("✓ Override to 'signed_only' -> 200")
    
    # Verify override applied
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    packet = resp.json()
    evidence = packet.get("evidence", [])
    closeout_item = next((e for e in evidence if e.get("id") == "closeout"), None)
    if not closeout_item or closeout_item.get("confidence") != "signed_only":
        fail(f"Override not applied: {closeout_item}")
    log("✓ Override verified: closeout confidence is 'signed_only'")
    
    # Test clear override with "auto"
    log("\n--- Testing clear override with 'auto' ---")
    resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/confidence",
                         json={"item_id": "closeout", "confidence": "auto"},
                         headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Clear override failed: {resp.status_code} {resp.text}")
    log("✓ Clear override with 'auto' -> 200")
    
    # Verify override cleared
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    packet = resp.json()
    evidence = packet.get("evidence", [])
    closeout_item = next((e for e in evidence if e.get("id") == "closeout"), None)
    if not closeout_item or closeout_item.get("confidence") != "replay_verified":
        fail(f"Override not cleared: {closeout_item}")
    log("✓ Override cleared: closeout confidence back to 'replay_verified'")
    
    log("\n✓✓✓ TEST AREA 1 PASSED ✓✓✓")

def test_2_canonical_proof_packet_shape():
    """
    TEST AREA 2: CANONICAL PROOF PACKET SHAPE
    - Verify all required top-level keys are present
    - Verify authorization includes principal_id, agent_id, sid, source_harness (null for UI-created tasks)
    - Verify receipts includes sha256 closeout receipt and event_chain_head receipt
    - Verify redactions == []
    """
    log("\n" + "="*60)
    log("TEST AREA 2: CANONICAL PROOF PACKET SHAPE")
    log("="*60)
    
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Proof packet failed: {resp.status_code} {resp.text}")
    
    packet = resp.json()
    
    # Verify all required top-level keys
    required_keys = [
        "product_id", "artifact_kind", "packet_version", "generated_utc",
        "tenant_id", "workspace_id", "project_id", "task", "authorization",
        "scope", "sessions", "session_lineage", "checkpoints", "signals",
        "evidence", "confidence_summary", "receipts", "access_log_summary",
        "redactions", "closeout", "claim_boundary", "integrity", "events",
        "disclaimer"
    ]
    
    log(f"--- Verifying {len(required_keys)} required top-level keys ---")
    missing_keys = [k for k in required_keys if k not in packet]
    if missing_keys:
        fail(f"Missing required keys: {missing_keys}")
    log(f"✓ All {len(required_keys)} required top-level keys present")
    
    # Verify specific values
    if packet.get("product_id") != "if.blackboard":
        fail(f"product_id should be 'if.blackboard', got: {packet.get('product_id')}")
    log("✓ product_id == 'if.blackboard'")
    
    if packet.get("artifact_kind") != "proof_packet":
        fail(f"artifact_kind should be 'proof_packet', got: {packet.get('artifact_kind')}")
    log("✓ artifact_kind == 'proof_packet'")
    
    # Verify authorization structure
    log("\n--- Verifying authorization structure ---")
    authorization = packet.get("authorization", {})
    auth_required_keys = ["principal_id", "agent_id", "sid", "source_harness"]
    for key in auth_required_keys:
        if key not in authorization:
            fail(f"Missing authorization key: {key}")
    log(f"✓ authorization includes: {', '.join(auth_required_keys)}")
    
    # For UI-created tasks, these should be null
    if authorization.get("source_harness") is not None:
        log(f"  Note: source_harness = {authorization.get('source_harness')} (expected null for UI-created task)")
    else:
        log("✓ source_harness == null (UI-created task)")
    
    # Verify receipts
    log("\n--- Verifying receipts ---")
    receipts = packet.get("receipts", [])
    if not isinstance(receipts, list):
        fail(f"receipts should be list, got: {type(receipts)}")
    
    sha256_receipt = next((r for r in receipts if r.get("kind") == "sha256" and r.get("scope") == "closeout"), None)
    if not sha256_receipt:
        fail("Missing sha256 closeout receipt")
    
    closeout = packet.get("closeout", {})
    result_hash = closeout.get("result_hash")
    if sha256_receipt.get("ref") != result_hash:
        fail(f"sha256 receipt ref mismatch: {sha256_receipt.get('ref')} != {result_hash}")
    log("✓ receipts includes sha256 closeout receipt (ref == closeout result_hash)")
    
    chain_head_receipt = next((r for r in receipts if r.get("kind") == "event_chain_head"), None)
    if not chain_head_receipt:
        fail("Missing event_chain_head receipt")
    log("✓ receipts includes event_chain_head receipt")
    
    # Verify redactions
    log("\n--- Verifying redactions ---")
    redactions = packet.get("redactions", [])
    if redactions != []:
        fail(f"redactions should be [], got: {redactions}")
    log("✓ redactions == []")
    
    log("\n✓✓✓ TEST AREA 2 PASSED ✓✓✓")

def test_3_access_log():
    """
    TEST AREA 3: ACCESS LOG
    - Call GET /proof-packet multiple times
    - Call GET /proof-packet.json once
    - Call GET /proof-packet.pdf once
    - Verify access_log_summary is non-empty and contains viewer, viewer_type, surface, ts
    - Verify export_json and export_pdf surfaces appear
    """
    log("\n" + "="*60)
    log("TEST AREA 3: ACCESS LOG")
    log("="*60)
    
    # Call proof-packet view multiple times
    log("--- Calling GET /proof-packet (view) 2 times ---")
    for i in range(2):
        resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                           headers=auth_headers())
        if resp.status_code != 200:
            fail(f"Proof packet view failed: {resp.status_code} {resp.text}")
    log("✓ Called view 2 times")
    
    # Call JSON export
    log("--- Calling GET /proof-packet.json (export_json) ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet.json",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"JSON export failed: {resp.status_code} {resp.text}")
    log("✓ Called export_json")
    
    # Call PDF export
    log("--- Calling GET /proof-packet.pdf (export_pdf) ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet.pdf",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"PDF export failed: {resp.status_code} {resp.text}")
    log("✓ Called export_pdf")
    
    # Get proof packet again and check access_log_summary
    log("\n--- Verifying access_log_summary ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Proof packet failed: {resp.status_code} {resp.text}")
    
    packet = resp.json()
    access_log_summary = packet.get("access_log_summary", [])
    
    if not isinstance(access_log_summary, list):
        fail(f"access_log_summary should be list, got: {type(access_log_summary)}")
    
    if len(access_log_summary) == 0:
        fail("access_log_summary is empty")
    
    log(f"✓ access_log_summary is non-empty ({len(access_log_summary)} entries)")
    
    # Verify structure of entries
    required_fields = ["viewer", "viewer_type", "surface", "ts"]
    for entry in access_log_summary:
        for field in required_fields:
            if field not in entry:
                fail(f"Missing field '{field}' in access_log entry: {entry}")
    log(f"✓ All entries have required fields: {', '.join(required_fields)}")
    
    # Verify surfaces
    surfaces = [e.get("surface") for e in access_log_summary]
    if "export_json" not in surfaces:
        fail(f"export_json surface not found in access log. Surfaces: {surfaces}")
    log("✓ export_json surface appears in access log")
    
    if "export_pdf" not in surfaces:
        fail(f"export_pdf surface not found in access log. Surfaces: {surfaces}")
    log("✓ export_pdf surface appears in access log")
    
    if "view" not in surfaces:
        fail(f"view surface not found in access log. Surfaces: {surfaces}")
    log("✓ view surface appears in access log")
    
    log("\n✓✓✓ TEST AREA 3 PASSED ✓✓✓")

def test_4_agent_ingest_alignment():
    """
    TEST AREA 4: AGENT INGEST ALIGNMENT (X-API-Key + idempotency + harness fields)
    - Create API key
    - Use X-API-Key header (NO bearer) to create task with agent_id, sid, principal_id, source_harness, idempotency_key
    - Verify task created with created_by.type == "agent"
    - Get proof-packet and verify authorization.agent_id, sid, principal_id, source_harness
    - Test idempotency: POST with same idempotency_key returns same task_id
    - Test different idempotency_key creates new task
    - Test invalid X-API-Key returns 401
    """
    global api_key
    log("\n" + "="*60)
    log("TEST AREA 4: AGENT INGEST ALIGNMENT")
    log("="*60)
    
    # Create API key
    log("--- Creating API key ---")
    resp = requests.post(f"{BASE_URL}/blackboard/api-keys",
                        json={"name": "rook"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"API key creation failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    api_key = data.get("key")
    if not api_key or not api_key.startswith("bbk_"):
        fail(f"Invalid API key: {api_key}")
    log(f"✓ Created API key: {api_key[:20]}...")
    
    # Create task with X-API-Key header (NO bearer)
    log("\n--- Creating agent task with X-API-Key (NO bearer) ---")
    agent_task_payload = {
        "title": "agent task A",
        "agent": "botA",
        "agent_id": "agent-stable-1",
        "sid": "sid-123",
        "principal_id": "prin-9",
        "source_harness": "rook",
        "idempotency_key": "idem-001"
    }
    
    resp = requests.post(f"{BASE_URL}/blackboard/ingest/tasks",
                        json=agent_task_payload,
                        headers={"X-API-Key": api_key})
    if resp.status_code != 200:
        fail(f"Agent task creation failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    agent_task_id = data.get("task_id")
    if not agent_task_id or not agent_task_id.startswith("BB-"):
        fail(f"Invalid agent task_id: {agent_task_id}")
    
    created_by = data.get("created_by", {})
    if created_by.get("type") != "agent":
        fail(f"created_by.type should be 'agent', got: {created_by.get('type')}")
    log(f"✓ Created agent task: {agent_task_id}, created_by.type == 'agent'")
    
    # Get proof-packet and verify harness fields
    log("\n--- Verifying harness fields in proof-packet ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{agent_task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Proof packet failed: {resp.status_code} {resp.text}")
    
    packet = resp.json()
    authorization = packet.get("authorization", {})
    
    if authorization.get("agent_id") != "agent-stable-1":
        fail(f"authorization.agent_id should be 'agent-stable-1', got: {authorization.get('agent_id')}")
    log("✓ authorization.agent_id == 'agent-stable-1'")
    
    if authorization.get("sid") != "sid-123":
        fail(f"authorization.sid should be 'sid-123', got: {authorization.get('sid')}")
    log("✓ authorization.sid == 'sid-123'")
    
    if authorization.get("principal_id") != "prin-9":
        fail(f"authorization.principal_id should be 'prin-9', got: {authorization.get('principal_id')}")
    log("✓ authorization.principal_id == 'prin-9'")
    
    if authorization.get("source_harness") != "rook":
        fail(f"authorization.source_harness should be 'rook', got: {authorization.get('source_harness')}")
    log("✓ authorization.source_harness == 'rook'")
    
    # Test idempotency: same idempotency_key returns same task_id
    log("\n--- Testing idempotency (same key) ---")
    resp = requests.post(f"{BASE_URL}/blackboard/ingest/tasks",
                        json={
                            "title": "different title",
                            "idempotency_key": "idem-001"
                        },
                        headers={"X-API-Key": api_key})
    if resp.status_code != 200:
        fail(f"Idempotent request failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    returned_task_id = data.get("task_id")
    if returned_task_id != agent_task_id:
        fail(f"Idempotency failed: expected {agent_task_id}, got {returned_task_id}")
    log(f"✓ Same idempotency_key returns same task_id: {returned_task_id}")
    
    # Test different idempotency_key creates new task
    log("\n--- Testing different idempotency_key ---")
    resp = requests.post(f"{BASE_URL}/blackboard/ingest/tasks",
                        json={
                            "title": "agent task B",
                            "idempotency_key": "idem-002"
                        },
                        headers={"X-API-Key": api_key})
    if resp.status_code != 200:
        fail(f"New task creation failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    new_task_id = data.get("task_id")
    if new_task_id == agent_task_id:
        fail(f"Different idempotency_key should create new task, got same: {new_task_id}")
    log(f"✓ Different idempotency_key creates new task: {new_task_id}")
    
    # Test invalid X-API-Key returns 401
    log("\n--- Testing invalid X-API-Key ---")
    resp = requests.post(f"{BASE_URL}/blackboard/ingest/tasks",
                        json={"title": "should fail"},
                        headers={"X-API-Key": "bbk_invalid_key_12345"})
    if resp.status_code != 401:
        fail(f"Invalid API key should return 401, got: {resp.status_code}")
    log("✓ Invalid X-API-Key -> 401")
    
    log("\n✓✓✓ TEST AREA 4 PASSED ✓✓✓")

def test_5_regression():
    """
    TEST AREA 5: REGRESSION
    - GET /api/blackboard/stats -> 200
    - GET /api/blackboard/tasks?queue=open -> 200
    - POST /tasks -> 200
    - PUT /claim-boundary -> 200 and echoed in packet
    """
    log("\n" + "="*60)
    log("TEST AREA 5: REGRESSION")
    log("="*60)
    
    # GET /stats
    log("--- Testing GET /stats ---")
    resp = requests.get(f"{BASE_URL}/blackboard/stats",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"GET /stats failed: {resp.status_code} {resp.text}")
    stats = resp.json()
    log(f"✓ GET /stats -> 200 (total: {stats.get('total')})")
    
    # GET /tasks?queue=open
    log("--- Testing GET /tasks?queue=open ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks?queue=open",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"GET /tasks?queue=open failed: {resp.status_code} {resp.text}")
    tasks = resp.json()
    log(f"✓ GET /tasks?queue=open -> 200 ({len(tasks)} tasks)")
    
    # POST /tasks
    log("--- Testing POST /tasks ---")
    resp = requests.post(f"{BASE_URL}/blackboard/tasks",
                        json={"title": "Regression test task", "priority": "low"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"POST /tasks failed: {resp.status_code} {resp.text}")
    log("✓ POST /tasks -> 200")
    
    # PUT /claim-boundary
    log("--- Testing PUT /claim-boundary ---")
    claim_data = {
        "verified": ["test claim"],
        "design_partner": [],
        "roadmap": [],
        "not_claimed": []
    }
    resp = requests.put(f"{BASE_URL}/blackboard/tasks/{task_id}/claim-boundary",
                       json=claim_data,
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"PUT /claim-boundary failed: {resp.status_code} {resp.text}")
    log("✓ PUT /claim-boundary -> 200")
    
    # Verify claim-boundary echoed in packet
    log("--- Verifying claim-boundary in proof-packet ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Proof packet failed: {resp.status_code} {resp.text}")
    
    packet = resp.json()
    claim_boundary = packet.get("claim_boundary", {})
    if claim_boundary.get("verified") != ["test claim"]:
        fail(f"claim_boundary not echoed correctly: {claim_boundary}")
    log("✓ claim-boundary echoed in proof-packet")
    
    log("\n✓✓✓ TEST AREA 5 PASSED ✓✓✓")

def main():
    log("=" * 60)
    log("IF.ROOK HARNESS ALIGNMENT TEST SUITE")
    log("Testing: canonical proof-packet shape, 6 confidence classes,")
    log("         access log, agent ingest idempotency+harness fields")
    log("=" * 60)
    
    try:
        setup()
        test_1_canonical_confidence_classes()
        test_2_canonical_proof_packet_shape()
        test_3_access_log()
        test_4_agent_ingest_alignment()
        test_5_regression()
        
        log("\n" + "=" * 60)
        log("✓✓✓ ALL TESTS PASSED ✓✓✓")
        log("=" * 60)
        log("\nSUMMARY:")
        log("  ✓ TEST AREA 1: Canonical confidence classes (6, snake_case)")
        log("  ✓ TEST AREA 2: Canonical proof packet shape")
        log("  ✓ TEST AREA 3: Access log")
        log("  ✓ TEST AREA 4: Agent ingest alignment (X-API-Key + idempotency + harness)")
        log("  ✓ TEST AREA 5: Regression")
        
    except Exception as e:
        log(f"\n[ERROR] Unexpected exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
