#!/usr/bin/env python3
"""
Comprehensive backend test suite for Stacklight Blackboard Proof Desk.
Tests hash-chained events, confidence classes, claim boundary, and proof packet downloads.
"""
import requests
import json
import sys
import time

# Base URL from frontend/.env
BASE_URL = "https://d8001967-9d61-45a1-b25a-ee810f673cc6.preview.emergentagent.com/api"

# Test credentials from /app/memory/test_credentials.md
ADMIN_EMAIL = "blackboard_admin@example.com"
ADMIN_PASSWORD = "Test1234!"
ADMIN_ORG = "Blackboard Test Org"

# Global state
token = None
task_id = None
artifact_id = None

def log(msg):
    print(f"[TEST] {msg}")

def fail(msg):
    print(f"[FAIL] {msg}")
    sys.exit(1)

def auth_headers():
    return {"Authorization": f"Bearer {token}"}

def test_setup():
    """Setup: Register/login admin and enable entitlement."""
    global token
    log("=== SETUP: Register/Login Admin ===")
    
    # Try to register (may fail if already exists)
    resp = requests.post(f"{BASE_URL}/auth/register", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD,
        "name": "Blackboard Admin",
        "org_name": ADMIN_ORG
    })
    if resp.status_code in (200, 201):
        log(f"✓ Registered admin: {ADMIN_EMAIL}")
        token = resp.json().get("token")
    elif resp.status_code == 400 and "already exists" in resp.text.lower():
        log(f"Admin already exists, logging in...")
        resp = requests.post(f"{BASE_URL}/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        if resp.status_code != 200:
            fail(f"Login failed: {resp.status_code} {resp.text}")
        token = resp.json().get("token")
        log(f"✓ Logged in as {ADMIN_EMAIL}")
    else:
        fail(f"Registration failed: {resp.status_code} {resp.text}")
    
    if not token:
        fail("No token received")
    
    # Enable entitlement
    log("Enabling Blackboard entitlement...")
    resp = requests.post(f"{BASE_URL}/blackboard/entitlement", 
                        json={"enabled": True}, 
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Failed to enable entitlement: {resp.status_code} {resp.text}")
    log("✓ Blackboard entitlement enabled")

def test_create_task():
    """Create a fresh task for Proof Desk testing."""
    global task_id
    log("\n=== TEST: Create Task for Proof Desk ===")
    
    resp = requests.post(f"{BASE_URL}/blackboard/tasks", 
                        json={
                            "title": "Proof Desk verification",
                            "priority": "high",
                            "owner_label": "martin",
                            "intent": "verify proof desk",
                            "acceptance_criteria": ["crit one", "crit two"]
                        },
                        headers=auth_headers())
    
    if resp.status_code != 200:
        fail(f"Task creation failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    task_id = data.get("task_id")
    if not task_id or not task_id.startswith("BB-"):
        fail(f"Invalid task_id: {task_id}")
    
    log(f"✓ Created task: {task_id}")
    return task_id

def test_add_events():
    """Add several events to build the hash chain."""
    log("\n=== TEST: Add Events (Build Hash Chain) ===")
    global artifact_id
    
    # 1. Add checkpoint
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/checkpoints",
                        json={"type": "progress", "body": "x"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Checkpoint failed: {resp.status_code} {resp.text}")
    log("✓ Added checkpoint (progress)")
    
    # 2. Add signal (verification)
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/signals",
                        json={"type": "verification", "body": "checked"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Signal failed: {resp.status_code} {resp.text}")
    
    # Get signal_id for later resolution
    task_data = resp.json()
    signals = task_data.get("signals", [])
    signal_id = signals[-1]["id"] if signals else None
    log(f"✓ Added signal (verification), signal_id: {signal_id}")
    
    # 3. Resolve the verification signal (needed for replay-verified closeout)
    if signal_id:
        resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/signals/{signal_id}",
                            json={"resolution": "verified"},
                            headers=auth_headers())
        if resp.status_code != 200:
            fail(f"Signal resolution failed: {resp.status_code} {resp.text}")
        log("✓ Resolved verification signal")
    
    # 4. Add artifact (URL)
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/artifacts",
                        json={"kind": "url", "ref": "https://ci/run/1", "label": "CI"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Artifact failed: {resp.status_code} {resp.text}")
    
    task_data = resp.json()
    artifacts = task_data.get("artifact_refs", [])
    artifact_id = artifacts[-1]["id"] if artifacts else None
    log(f"✓ Added artifact (url), artifact_id: {artifact_id}")
    
    # 5. Add closeout
    resp = requests.post(f"{BASE_URL}/blackboard/tasks/{task_id}/closeout",
                        json={
                            "result": "ok",
                            "outcome": "success",
                            "evidence_refs": ["https://e/1", "abc1234", "just a note"]
                        },
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Closeout failed: {resp.status_code} {resp.text}")
    
    data = resp.json()
    result_hash = data.get("closeout", {}).get("result_hash")
    if not result_hash or len(result_hash) != 64:
        fail(f"Invalid result_hash: {result_hash}")
    log(f"✓ Added closeout, result_hash: {result_hash[:16]}...")

def test_hash_chain_integrity():
    """Test 1: Tamper-evident hash chain via proof-packet integrity."""
    log("\n=== TEST 1: HASH CHAIN INTEGRITY ===")
    
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Proof packet failed: {resp.status_code} {resp.text}")
    
    packet = resp.json()
    integrity = packet.get("integrity", {})
    
    # Verify integrity object structure
    required_keys = ["total", "chained", "intact", "head", "result_hash"]
    for key in required_keys:
        if key not in integrity:
            fail(f"Missing integrity key: {key}")
    
    total = integrity.get("total")
    chained = integrity.get("chained")
    intact = integrity.get("intact")
    head = integrity.get("head")
    result_hash = integrity.get("result_hash")
    
    # Verify types and values
    if not isinstance(total, int) or total <= 0:
        fail(f"Invalid total: {total}")
    
    if not isinstance(chained, int) or chained <= 0:
        fail(f"Invalid chained: {chained}")
    
    # For a freshly created task, all events should be chained
    if chained != total:
        fail(f"Not all events chained: {chained}/{total}")
    
    if not isinstance(intact, bool) or not intact:
        fail(f"Chain not intact: {intact}")
    
    if not isinstance(head, str) or len(head) != 64:
        fail(f"Invalid head hash: {head}")
    
    if not isinstance(result_hash, str) or len(result_hash) != 64:
        fail(f"Invalid result_hash: {result_hash}")
    
    log(f"✓ Integrity check passed:")
    log(f"  - total: {total}, chained: {chained}, intact: {intact}")
    log(f"  - head: {head[:16]}...")
    log(f"  - result_hash: {result_hash[:16]}...")

def test_confidence_classes():
    """Test 2: Confidence classes (auto + override)."""
    log("\n=== TEST 2: CONFIDENCE CLASSES ===")
    
    # Get proof packet
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Proof packet failed: {resp.status_code} {resp.text}")
    
    packet = resp.json()
    evidence = packet.get("evidence", [])
    confidence_summary = packet.get("confidence_summary", {})
    
    log(f"Evidence items: {len(evidence)}")
    log(f"Confidence summary: {confidence_summary}")
    
    # Verify auto confidence for each evidence item
    # Expected:
    # - artifact (url) -> "witnessed"
    # - closeout_ref "https://e/1" -> "witnessed"
    # - closeout_ref "abc1234" -> "witnessed" (looks like commit hash)
    # - closeout_ref "just a note" -> "inferred"
    # - closeout seal -> "replay-verified" (because verification signal was resolved)
    
    artifact_item = None
    closeout_item = None
    ref_items = []
    
    for item in evidence:
        source = item.get("source")
        if source == "artifact":
            artifact_item = item
            if item.get("auto_confidence") != "witnessed":
                fail(f"Artifact auto_confidence should be 'witnessed', got: {item.get('auto_confidence')}")
            log(f"✓ Artifact auto_confidence: witnessed")
        elif source == "closeout_ref":
            ref_items.append(item)
        elif source == "closeout_seal":
            closeout_item = item
            if item.get("auto_confidence") != "replay-verified":
                fail(f"Closeout auto_confidence should be 'replay-verified', got: {item.get('auto_confidence')}")
            log(f"✓ Closeout seal auto_confidence: replay-verified")
    
    # Check closeout_refs
    for item in ref_items:
        ref = item.get("ref", "")
        auto = item.get("auto_confidence")
        if ref.startswith("http") or (len(ref) >= 7 and all(c in "0123456789abcdef" for c in ref)):
            if auto != "witnessed":
                fail(f"Ref '{ref}' should be 'witnessed', got: {auto}")
        else:
            if auto != "inferred":
                fail(f"Ref '{ref}' should be 'inferred', got: {auto}")
        log(f"✓ Ref '{ref}' auto_confidence: {auto}")
    
    # Verify confidence_summary is an object counting each class
    if not isinstance(confidence_summary, dict):
        fail(f"confidence_summary should be dict, got: {type(confidence_summary)}")
    log(f"✓ Confidence summary structure valid")
    
    # Test override: change artifact confidence to "not-claimed"
    log("\n--- Testing confidence override ---")
    if not artifact_item:
        fail("No artifact item found for override test")
    
    artifact_item_id = artifact_item.get("id")
    resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/confidence",
                         json={"item_id": artifact_item_id, "confidence": "not-claimed"},
                         headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Confidence override failed: {resp.status_code} {resp.text}")
    log(f"✓ Override artifact confidence to 'not-claimed'")
    
    # Re-get proof packet and verify override
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    packet = resp.json()
    evidence = packet.get("evidence", [])
    
    artifact_item = next((e for e in evidence if e.get("id") == artifact_item_id), None)
    if not artifact_item:
        fail("Artifact item not found after override")
    
    if artifact_item.get("confidence") != "not-claimed":
        fail(f"Override failed: confidence is {artifact_item.get('confidence')}, expected 'not-claimed'")
    
    if artifact_item.get("auto_confidence") != "witnessed":
        fail(f"auto_confidence should remain 'witnessed', got: {artifact_item.get('auto_confidence')}")
    
    log(f"✓ Override verified: confidence='not-claimed', auto_confidence='witnessed'")
    
    # Clear override (set to "auto")
    log("\n--- Testing confidence override clear ---")
    resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/confidence",
                         json={"item_id": artifact_item_id, "confidence": "auto"},
                         headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Confidence clear failed: {resp.status_code} {resp.text}")
    log(f"✓ Cleared override (set to 'auto')")
    
    # Re-get and verify
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    packet = resp.json()
    evidence = packet.get("evidence", [])
    
    artifact_item = next((e for e in evidence if e.get("id") == artifact_item_id), None)
    if artifact_item.get("confidence") != "witnessed":
        fail(f"After clear, confidence should be 'witnessed', got: {artifact_item.get('confidence')}")
    log(f"✓ Override cleared: confidence back to 'witnessed'")
    
    # Test invalid confidence
    log("\n--- Testing invalid confidence ---")
    resp = requests.patch(f"{BASE_URL}/blackboard/tasks/{task_id}/confidence",
                         json={"item_id": "closeout", "confidence": "bogus"},
                         headers=auth_headers())
    if resp.status_code != 400:
        fail(f"Invalid confidence should return 400, got: {resp.status_code}")
    log(f"✓ Invalid confidence rejected with 400")

def test_claim_boundary():
    """Test 3: Claim boundary."""
    log("\n=== TEST 3: CLAIM BOUNDARY ===")
    
    # Set claim boundary
    claim_data = {
        "verified": ["Result sealed with SHA-256"],
        "design_partner": ["Pilot only"],
        "roadmap": ["BYO harness adapter"],
        "not_claimed": ["tamper-proof", "makes you compliant"]
    }
    
    resp = requests.put(f"{BASE_URL}/blackboard/tasks/{task_id}/claim-boundary",
                       json=claim_data,
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Claim boundary set failed: {resp.status_code} {resp.text}")
    log("✓ Claim boundary set")
    
    # Get proof packet and verify
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    packet = resp.json()
    claim_boundary = packet.get("claim_boundary", {})
    
    for key, expected_values in claim_data.items():
        actual_values = claim_boundary.get(key, [])
        if actual_values != expected_values:
            fail(f"Claim boundary mismatch for '{key}': expected {expected_values}, got {actual_values}")
    
    log(f"✓ Claim boundary verified: all four lists match")
    
    # Test partial update (only verified)
    log("\n--- Testing partial claim boundary update ---")
    resp = requests.put(f"{BASE_URL}/blackboard/tasks/{task_id}/claim-boundary",
                       json={"verified": ["a"]},
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Partial claim boundary failed: {resp.status_code} {resp.text}")
    
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    packet = resp.json()
    claim_boundary = packet.get("claim_boundary", {})
    
    if claim_boundary.get("verified") != ["a"]:
        fail(f"Verified should be ['a'], got: {claim_boundary.get('verified')}")
    
    # Other keys should default to []
    for key in ["design_partner", "roadmap", "not_claimed"]:
        if claim_boundary.get(key) != []:
            fail(f"Key '{key}' should default to [], got: {claim_boundary.get(key)}")
    
    log(f"✓ Partial update verified: omitted keys default to []")

def test_proof_packet_downloads():
    """Test 4: Proof packet downloads (JSON + PDF)."""
    log("\n=== TEST 4: PROOF PACKET DOWNLOADS ===")
    
    # Test JSON download
    log("--- Testing JSON download ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet.json",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"JSON download failed: {resp.status_code} {resp.text}")
    
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" not in content_type:
        fail(f"JSON Content-Type should be application/json, got: {content_type}")
    
    content_disp = resp.headers.get("Content-Disposition", "")
    if "attachment" not in content_disp or f"proof_packet_{task_id}.json" not in content_disp:
        fail(f"JSON Content-Disposition invalid: {content_disp}")
    
    # Verify JSON parses
    try:
        packet = resp.json()
    except Exception as e:
        fail(f"JSON parse failed: {e}")
    
    # Verify structure
    required_keys = ["task", "authorization", "scope", "session_lineage", "checkpoints", 
                    "signals", "evidence", "confidence_summary", "closeout", "claim_boundary", 
                    "integrity", "events", "disclaimer"]
    for key in required_keys:
        if key not in packet:
            fail(f"Missing key in JSON packet: {key}")
    
    log(f"✓ JSON download: 200, correct Content-Type and Content-Disposition")
    log(f"✓ JSON structure valid: all required keys present")
    
    # Test PDF download
    log("\n--- Testing PDF download ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet.pdf",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"PDF download failed: {resp.status_code} {resp.text}")
    
    content_type = resp.headers.get("Content-Type", "")
    if "application/pdf" not in content_type:
        fail(f"PDF Content-Type should be application/pdf, got: {content_type}")
    
    content_disp = resp.headers.get("Content-Disposition", "")
    if "attachment" not in content_disp or f"proof_packet_{task_id}.pdf" not in content_disp:
        fail(f"PDF Content-Disposition invalid: {content_disp}")
    
    # Verify PDF signature
    pdf_bytes = resp.content
    if not pdf_bytes.startswith(b"%PDF-"):
        fail(f"PDF should start with '%PDF-', got: {pdf_bytes[:10]}")
    
    if len(pdf_bytes) <= 1000:
        fail(f"PDF too small: {len(pdf_bytes)} bytes")
    
    log(f"✓ PDF download: 200, correct Content-Type and Content-Disposition")
    log(f"✓ PDF valid: starts with '%PDF-', size {len(pdf_bytes)} bytes")

def test_gating_auth():
    """Test 5: Gating and auth."""
    log("\n=== TEST 5: GATING & AUTH ===")
    
    # Test without token (401)
    log("--- Testing without auth token ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet")
    if resp.status_code != 401:
        fail(f"Should return 401 without token, got: {resp.status_code}")
    log("✓ Returns 401 without token")
    
    # Test with token (200)
    log("--- Testing with auth token ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/{task_id}/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"Should return 200 with token, got: {resp.status_code}")
    log("✓ Returns 200 with token")
    
    # Test non-existent task (404)
    log("--- Testing non-existent task ---")
    resp = requests.get(f"{BASE_URL}/blackboard/tasks/BB-9999/proof-packet",
                       headers=auth_headers())
    if resp.status_code != 404:
        fail(f"Should return 404 for non-existent task, got: {resp.status_code}")
    log("✓ Returns 404 for non-existent task")

def test_regression():
    """Test 6: Regression - core endpoints still work."""
    log("\n=== TEST 6: REGRESSION (Core Endpoints) ===")
    
    # POST /tasks
    resp = requests.post(f"{BASE_URL}/blackboard/tasks",
                        json={"title": "Regression test task", "priority": "low"},
                        headers=auth_headers())
    if resp.status_code != 200:
        fail(f"POST /tasks failed: {resp.status_code} {resp.text}")
    log("✓ POST /tasks works")
    
    # GET /tasks?queue=open
    resp = requests.get(f"{BASE_URL}/blackboard/tasks?queue=open",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"GET /tasks?queue=open failed: {resp.status_code} {resp.text}")
    tasks = resp.json()
    if not isinstance(tasks, list):
        fail(f"GET /tasks should return list, got: {type(tasks)}")
    log(f"✓ GET /tasks?queue=open works ({len(tasks)} tasks)")
    
    # GET /stats
    resp = requests.get(f"{BASE_URL}/blackboard/stats",
                       headers=auth_headers())
    if resp.status_code != 200:
        fail(f"GET /stats failed: {resp.status_code} {resp.text}")
    stats = resp.json()
    required_keys = ["total", "open", "ready", "blocked", "missing_dod", 
                    "missing_context", "done_missing_evidence", "done", "sessions_active"]
    for key in required_keys:
        if key not in stats:
            fail(f"Missing key in stats: {key}")
    log(f"✓ GET /stats works (total: {stats.get('total')})")

def main():
    log("=" * 60)
    log("STACKLIGHT BLACKBOARD PROOF DESK TEST SUITE")
    log("=" * 60)
    
    try:
        test_setup()
        test_create_task()
        test_add_events()
        test_hash_chain_integrity()
        test_confidence_classes()
        test_claim_boundary()
        test_proof_packet_downloads()
        test_gating_auth()
        test_regression()
        
        log("\n" + "=" * 60)
        log("✓✓✓ ALL TESTS PASSED ✓✓✓")
        log("=" * 60)
        
    except Exception as e:
        log(f"\n[ERROR] Unexpected exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
