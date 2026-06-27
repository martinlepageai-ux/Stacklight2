#!/usr/bin/env python3
"""
Comprehensive backend test for Stacklight Blackboard module.
Tests all endpoints according to the review request.
"""
import requests
import json
import sys
import re

# Backend URL from frontend/.env
BASE_URL = "https://d8001967-9d61-45a1-b25a-ee810f673cc6.preview.emergentagent.com"
API_BASE = f"{BASE_URL}/api"

# Test credentials from /app/memory/test_credentials.md
TEST_EMAIL = "blackboard_admin@example.com"
TEST_PASSWORD = "Test1234!"
TEST_ORG_NAME = "Blackboard Test Org"
TEST_NAME = "BB Admin"

# Global state
token = None
api_key = None
task_ids = []
session_ids = []
signal_ids = []
tool_id = None

def log(msg, level="INFO"):
    """Print test log message."""
    print(f"[{level}] {msg}")

def register_or_login():
    """Register a fresh admin org or login if already exists."""
    global token
    
    # Try to register
    log("Attempting to register admin user...")
    resp = requests.post(f"{API_BASE}/auth/register", json={
        "email": TEST_EMAIL,
        "password": TEST_PASSWORD,
        "name": TEST_NAME,
        "org_name": TEST_ORG_NAME
    })
    
    if resp.status_code in (200, 201):
        log("✓ Registration successful")
        data = resp.json()
        token = data.get("token")
        log(f"✓ Got token: {token[:20]}...")
        return True
    elif resp.status_code == 400 and "already exists" in resp.text.lower():
        log("User already exists, attempting login...")
        resp = requests.post(f"{API_BASE}/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if resp.status_code == 200:
            log("✓ Login successful")
            data = resp.json()
            token = data.get("token")
            log(f"✓ Got token: {token[:20]}...")
            return True
        else:
            log(f"✗ Login failed: {resp.status_code} {resp.text}", "ERROR")
            return False
    else:
        log(f"✗ Registration failed: {resp.status_code} {resp.text}", "ERROR")
        return False

def headers():
    """Return auth headers."""
    return {"Authorization": f"Bearer {token}"}

def api_key_headers():
    """Return API key headers."""
    return {"X-API-Key": api_key}

# ===================================================================
# A) ENTITLEMENT GATING
# ===================================================================
def test_entitlement_gating():
    """Test entitlement gating before and after enabling."""
    log("\n=== A) ENTITLEMENT GATING ===")
    
    # Check current entitlement status
    log("1. GET /api/blackboard/entitlement (should show disabled initially)")
    resp = requests.get(f"{API_BASE}/blackboard/entitlement", headers=headers())
    if resp.status_code != 200:
        log(f"✗ GET entitlement failed: {resp.status_code} {resp.text}", "ERROR")
        return False
    data = resp.json()
    log(f"✓ Entitlement status: {data}")
    
    # If already enabled, disable it first to test gating
    if data.get("enabled"):
        log("Entitlement already enabled, disabling to test gating...")
        resp = requests.post(f"{API_BASE}/blackboard/entitlement", 
                            headers=headers(), 
                            json={"enabled": False})
        if resp.status_code != 200:
            log(f"✗ Failed to disable: {resp.status_code} {resp.text}", "ERROR")
            return False
        log("✓ Disabled entitlement")
    
    # Test gated endpoints BEFORE enabling (should return 402)
    log("2. Testing gated endpoints BEFORE enabling (should return 402)")
    
    resp = requests.get(f"{API_BASE}/blackboard/stats", headers=headers())
    if resp.status_code != 402:
        log(f"✗ GET /stats should return 402 when disabled, got {resp.status_code}", "ERROR")
        return False
    log("✓ GET /stats returns 402 when disabled")
    
    resp = requests.post(f"{API_BASE}/blackboard/tasks", 
                        headers=headers(), 
                        json={"title": "Test"})
    if resp.status_code != 402:
        log(f"✗ POST /tasks should return 402 when disabled, got {resp.status_code}", "ERROR")
        return False
    log("✓ POST /tasks returns 402 when disabled")
    
    # Enable entitlement
    log("3. POST /api/blackboard/entitlement {enabled: true}")
    resp = requests.post(f"{API_BASE}/blackboard/entitlement", 
                        headers=headers(), 
                        json={"enabled": True})
    if resp.status_code != 200:
        log(f"✗ Failed to enable: {resp.status_code} {resp.text}", "ERROR")
        return False
    data = resp.json()
    if not data.get("enabled"):
        log(f"✗ Entitlement not enabled: {data}", "ERROR")
        return False
    log("✓ Entitlement enabled successfully")
    
    # Test gated endpoints AFTER enabling (should work)
    log("4. Testing gated endpoints AFTER enabling (should return 200)")
    
    resp = requests.get(f"{API_BASE}/blackboard/stats", headers=headers())
    if resp.status_code != 200:
        log(f"✗ GET /stats should return 200 when enabled, got {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ GET /stats returns 200 when enabled: {resp.json()}")
    
    log("✓ ENTITLEMENT GATING TESTS PASSED")
    return True

# ===================================================================
# B) TASK LIFECYCLE + APPEND-ONLY EVENTS
# ===================================================================
def test_task_lifecycle():
    """Test full task lifecycle with append-only events."""
    global task_ids, signal_ids
    log("\n=== B) TASK LIFECYCLE + APPEND-ONLY EVENTS ===")
    
    # 1. Create first task
    log("1. POST /api/blackboard/tasks (create task with acceptance criteria)")
    resp = requests.post(f"{API_BASE}/blackboard/tasks", headers=headers(), json={
        "title": "Test Task 1",
        "priority": "high",
        "owner_label": "agent-1",
        "intent": "Test the blackboard task lifecycle",
        "acceptance_criteria": ["Criterion A", "Criterion B"]
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create task: {resp.status_code} {resp.text}", "ERROR")
        return False
    task1 = resp.json()
    task_id_1 = task1.get("task_id")
    if not task_id_1 or not task_id_1.startswith("BB-"):
        log(f"✗ Invalid task_id: {task_id_1}", "ERROR")
        return False
    task_ids.append(task_id_1)
    log(f"✓ Created task: {task_id_1}, status: {task1.get('status')}")
    
    # Verify task_id format (BB-1001 or higher)
    match = re.match(r"BB-(\d+)", task_id_1)
    if not match or int(match.group(1)) < 1000:
        log(f"✗ Task ID format invalid: {task_id_1}", "ERROR")
        return False
    log(f"✓ Task ID format valid: {task_id_1}")
    
    # 2. Create second and third tasks (verify incrementing)
    log("2. Creating 2nd and 3rd tasks (verify task_id increments)")
    resp = requests.post(f"{API_BASE}/blackboard/tasks", headers=headers(), json={
        "title": "Test Task 2",
        "priority": "medium",
        "owner_label": "agent-2"
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create task 2: {resp.status_code} {resp.text}", "ERROR")
        return False
    task2 = resp.json()
    task_id_2 = task2.get("task_id")
    task_ids.append(task_id_2)
    
    resp = requests.post(f"{API_BASE}/blackboard/tasks", headers=headers(), json={
        "title": "Test Task 3",
        "priority": "low",
        "owner_label": "agent-3"
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create task 3: {resp.status_code} {resp.text}", "ERROR")
        return False
    task3 = resp.json()
    task_id_3 = task3.get("task_id")
    task_ids.append(task_id_3)
    
    # Verify incrementing
    num1 = int(re.match(r"BB-(\d+)", task_id_1).group(1))
    num2 = int(re.match(r"BB-(\d+)", task_id_2).group(1))
    num3 = int(re.match(r"BB-(\d+)", task_id_3).group(1))
    if num2 != num1 + 1 or num3 != num2 + 1:
        log(f"✗ Task IDs not incrementing: {task_id_1}, {task_id_2}, {task_id_3}", "ERROR")
        return False
    log(f"✓ Task IDs increment correctly: {task_id_1}, {task_id_2}, {task_id_3}")
    
    # 3. GET task with events
    log(f"3. GET /api/blackboard/tasks/{task_id_1} (verify events array)")
    resp = requests.get(f"{API_BASE}/blackboard/tasks/{task_id_1}", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to get task: {resp.status_code} {resp.text}", "ERROR")
        return False
    task = resp.json()
    events = task.get("events", [])
    if len(events) < 1:
        log(f"✗ No events found in task", "ERROR")
        return False
    created_event = [e for e in events if e.get("type") == "task.created"]
    if not created_event:
        log(f"✗ No task.created event found", "ERROR")
        return False
    log(f"✓ Task has {len(events)} event(s), including task.created")
    
    # 4. PUT acceptance criteria (toggle one done)
    log(f"4. PUT /api/blackboard/tasks/{task_id_1}/acceptance (toggle one done)")
    acceptance = task.get("acceptance_criteria", [])
    if len(acceptance) < 2:
        log(f"✗ Expected 2 acceptance criteria, got {len(acceptance)}", "ERROR")
        return False
    acceptance[0]["done"] = True
    resp = requests.put(f"{API_BASE}/blackboard/tasks/{task_id_1}/acceptance", 
                       headers=headers(), 
                       json={"criteria": acceptance})
    if resp.status_code != 200:
        log(f"✗ Failed to update acceptance: {resp.status_code} {resp.text}", "ERROR")
        return False
    updated_task = resp.json()
    updated_acceptance = updated_task.get("acceptance_criteria", [])
    if not updated_acceptance[0].get("done"):
        log(f"✗ Acceptance criterion not marked done", "ERROR")
        return False
    log(f"✓ Acceptance criterion toggled to done")
    
    # 5. POST checkpoint (progress)
    log(f"5. POST /api/blackboard/tasks/{task_id_1}/checkpoints (type: progress)")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_id_1}/checkpoints", 
                        headers=headers(), 
                        json={"type": "progress", "body": "Made good progress on task"})
    if resp.status_code != 200:
        log(f"✗ Failed to add checkpoint: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Added progress checkpoint")
    
    # 6. POST checkpoint (trap)
    log(f"6. POST /api/blackboard/tasks/{task_id_1}/checkpoints (type: trap)")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_id_1}/checkpoints", 
                        headers=headers(), 
                        json={"type": "trap", "body": "Encountered a trap/issue"})
    if resp.status_code != 200:
        log(f"✗ Failed to add trap checkpoint: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Added trap checkpoint")
    
    # 7. POST checkpoint with invalid type (should 400)
    log(f"7. POST checkpoint with invalid type (should 400)")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_id_1}/checkpoints", 
                        headers=headers(), 
                        json={"type": "invalid_type", "body": "Test"})
    if resp.status_code != 400:
        log(f"✗ Expected 400 for invalid checkpoint type, got {resp.status_code}", "ERROR")
        return False
    log(f"✓ Invalid checkpoint type returns 400")
    
    # 8. POST signal (blocker)
    log(f"8. POST /api/blackboard/tasks/{task_id_1}/signals (type: blocker)")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_id_1}/signals", 
                        headers=headers(), 
                        json={"type": "blocker", "body": "Blocked by external dependency"})
    if resp.status_code != 200:
        log(f"✗ Failed to add signal: {resp.status_code} {resp.text}", "ERROR")
        return False
    task_with_signal = resp.json()
    signals = task_with_signal.get("signals", [])
    if not signals:
        log(f"✗ No signals found after adding", "ERROR")
        return False
    signal_id = signals[-1].get("id")
    signal_ids.append(signal_id)
    is_blocked = task_with_signal.get("flags", {}).get("is_blocked")
    if not is_blocked:
        log(f"✗ Task should be blocked after adding blocker signal", "ERROR")
        return False
    log(f"✓ Added blocker signal, task is now blocked (flags.is_blocked=true)")
    
    # 9. POST signal with invalid type (should 400)
    log(f"9. POST signal with invalid type (should 400)")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_id_1}/signals", 
                        headers=headers(), 
                        json={"type": "invalid_signal", "body": "Test"})
    if resp.status_code != 400:
        log(f"✗ Expected 400 for invalid signal type, got {resp.status_code}", "ERROR")
        return False
    log(f"✓ Invalid signal type returns 400")
    
    # 10. PATCH signal (resolve)
    log(f"10. PATCH /api/blackboard/tasks/{task_id_1}/signals/{signal_id} (resolve)")
    resp = requests.patch(f"{API_BASE}/blackboard/tasks/{task_id_1}/signals/{signal_id}", 
                         headers=headers(), 
                         json={"resolution": "Dependency resolved"})
    if resp.status_code != 200:
        log(f"✗ Failed to resolve signal: {resp.status_code} {resp.text}", "ERROR")
        return False
    task_resolved = resp.json()
    is_blocked_after = task_resolved.get("flags", {}).get("is_blocked")
    if is_blocked_after:
        log(f"✗ Task should not be blocked after resolving signal", "ERROR")
        return False
    log(f"✓ Signal resolved, task no longer blocked (flags.is_blocked=false)")
    
    # 11. POST artifact
    log(f"11. POST /api/blackboard/tasks/{task_id_1}/artifacts")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_id_1}/artifacts", 
                        headers=headers(), 
                        json={"kind": "url", "ref": "https://example.com/report", "label": "Test Report"})
    if resp.status_code != 200:
        log(f"✗ Failed to add artifact: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Added artifact")
    
    # 12. PATCH status (in_progress)
    log(f"12. PATCH /api/blackboard/tasks/{task_id_1}/status (in_progress)")
    resp = requests.patch(f"{API_BASE}/blackboard/tasks/{task_id_1}/status", 
                         headers=headers(), 
                         json={"status": "in_progress"})
    if resp.status_code != 200:
        log(f"✗ Failed to update status: {resp.status_code} {resp.text}", "ERROR")
        return False
    task_in_progress = resp.json()
    if task_in_progress.get("status") != "in_progress":
        log(f"✗ Status not updated to in_progress", "ERROR")
        return False
    log(f"✓ Status updated to in_progress")
    
    # 13. PATCH status with invalid status (should 400)
    log(f"13. PATCH status with invalid status (should 400)")
    resp = requests.patch(f"{API_BASE}/blackboard/tasks/{task_id_1}/status", 
                         headers=headers(), 
                         json={"status": "invalid_status"})
    if resp.status_code != 400:
        log(f"✗ Expected 400 for invalid status, got {resp.status_code}", "ERROR")
        return False
    log(f"✓ Invalid status returns 400")
    
    # 14. POST closeout
    log(f"14. POST /api/blackboard/tasks/{task_id_1}/closeout")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_id_1}/closeout", 
                        headers=headers(), 
                        json={
                            "result": "Task completed successfully",
                            "outcome": "success",
                            "evidence_refs": ["https://example.com/evidence"]
                        })
    if resp.status_code != 200:
        log(f"✗ Failed to closeout task: {resp.status_code} {resp.text}", "ERROR")
        return False
    closed_task = resp.json()
    closeout = closed_task.get("closeout")
    if not closeout:
        log(f"✗ No closeout data in response", "ERROR")
        return False
    result_hash = closeout.get("result_hash")
    if not result_hash or len(result_hash) != 64:
        log(f"✗ Invalid result_hash (should be 64 hex chars): {result_hash}", "ERROR")
        return False
    if not re.match(r"^[0-9a-f]{64}$", result_hash):
        log(f"✗ result_hash not valid hex: {result_hash}", "ERROR")
        return False
    if closed_task.get("status") != "done":
        log(f"✗ Status should be 'done' after closeout, got {closed_task.get('status')}", "ERROR")
        return False
    log(f"✓ Closeout successful, result_hash: {result_hash[:16]}..., status: done")
    
    # 15. GET task again and verify all changes
    log(f"15. GET /api/blackboard/tasks/{task_id_1} (verify all changes)")
    resp = requests.get(f"{API_BASE}/blackboard/tasks/{task_id_1}", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to get task: {resp.status_code} {resp.text}", "ERROR")
        return False
    final_task = resp.json()
    events = final_task.get("events", [])
    
    # Verify events include checkpoint, signal, closeout
    event_types = [e.get("type") for e in events]
    required_events = ["task.created", "task.checkpoint", "signal.blocker", "signal.resolved", "task.closeout"]
    for req in required_events:
        if req not in event_types:
            log(f"✗ Missing event type: {req}", "ERROR")
            return False
    log(f"✓ All required events present: {len(events)} total events")
    
    log("✓ TASK LIFECYCLE TESTS PASSED")
    return True

# ===================================================================
# C) DERIVED QUEUES + STATS + EXPORT
# ===================================================================
def test_derived_queues_stats_export():
    """Test derived queues, stats, search, and export."""
    log("\n=== C) DERIVED QUEUES + STATS + EXPORT ===")
    
    # 1. GET stats
    log("1. GET /api/blackboard/stats")
    resp = requests.get(f"{API_BASE}/blackboard/stats", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to get stats: {resp.status_code} {resp.text}", "ERROR")
        return False
    stats = resp.json()
    required_keys = ["total", "open", "ready", "blocked", "missing_dod", "missing_context", 
                     "done_missing_evidence", "done", "sessions_active"]
    for key in required_keys:
        if key not in stats:
            log(f"✗ Missing key in stats: {key}", "ERROR")
            return False
    log(f"✓ Stats: {stats}")
    
    # 2. Create tasks for different queues
    log("2. Creating tasks for different queue scenarios")
    
    # Task with no acceptance_criteria (missing_dod)
    resp = requests.post(f"{API_BASE}/blackboard/tasks", headers=headers(), json={
        "title": "Task Missing DoD",
        "owner_label": "agent-test"
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create task: {resp.status_code} {resp.text}", "ERROR")
        return False
    task_missing_dod = resp.json()
    task_ids.append(task_missing_dod.get("task_id"))
    log(f"✓ Created task without acceptance criteria: {task_missing_dod.get('task_id')}")
    
    # Task with no checkpoints (missing_context)
    resp = requests.post(f"{API_BASE}/blackboard/tasks", headers=headers(), json={
        "title": "Task Missing Context",
        "owner_label": "agent-test",
        "acceptance_criteria": ["Has DoD"]
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create task: {resp.status_code} {resp.text}", "ERROR")
        return False
    task_missing_context = resp.json()
    task_ids.append(task_missing_context.get("task_id"))
    log(f"✓ Created task without checkpoints: {task_missing_context.get('task_id')}")
    
    # Done task with no evidence (done_missing_evidence)
    resp = requests.post(f"{API_BASE}/blackboard/tasks", headers=headers(), json={
        "title": "Task Done No Evidence",
        "owner_label": "agent-test",
        "acceptance_criteria": ["Done"]
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create task: {resp.status_code} {resp.text}", "ERROR")
        return False
    task_no_evidence = resp.json()
    task_no_evidence_id = task_no_evidence.get("task_id")
    task_ids.append(task_no_evidence_id)
    
    # Close it without evidence
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_no_evidence_id}/closeout", 
                        headers=headers(), 
                        json={"result": "Done", "outcome": "success"})
    if resp.status_code != 200:
        log(f"✗ Failed to closeout task: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Created done task without evidence: {task_no_evidence_id}")
    
    # 3. Test queue filters
    log("3. Testing queue filters")
    
    queues = ["open", "ready", "missing_dod", "missing_context", "done_missing_evidence", "done", "all"]
    for queue in queues:
        resp = requests.get(f"{API_BASE}/blackboard/tasks?queue={queue}", headers=headers())
        if resp.status_code != 200:
            log(f"✗ Failed to get queue {queue}: {resp.status_code} {resp.text}", "ERROR")
            return False
        tasks = resp.json()
        log(f"✓ Queue '{queue}': {len(tasks)} tasks")
    
    # Verify missing_dod queue contains our task
    resp = requests.get(f"{API_BASE}/blackboard/tasks?queue=missing_dod", headers=headers())
    missing_dod_tasks = resp.json()
    missing_dod_ids = [t.get("task_id") for t in missing_dod_tasks]
    if task_missing_dod.get("task_id") not in missing_dod_ids:
        log(f"✗ Task without acceptance criteria not in missing_dod queue", "ERROR")
        return False
    log(f"✓ Task without acceptance criteria appears in missing_dod queue")
    
    # Verify missing_context queue contains our task
    resp = requests.get(f"{API_BASE}/blackboard/tasks?queue=missing_context", headers=headers())
    missing_context_tasks = resp.json()
    missing_context_ids = [t.get("task_id") for t in missing_context_tasks]
    if task_missing_context.get("task_id") not in missing_context_ids:
        log(f"✗ Task without checkpoints not in missing_context queue", "ERROR")
        return False
    log(f"✓ Task without checkpoints appears in missing_context queue")
    
    # Verify done_missing_evidence queue contains our task
    resp = requests.get(f"{API_BASE}/blackboard/tasks?queue=done_missing_evidence", headers=headers())
    done_missing_evidence_tasks = resp.json()
    done_missing_evidence_ids = [t.get("task_id") for t in done_missing_evidence_tasks]
    if task_no_evidence_id not in done_missing_evidence_ids:
        log(f"✗ Done task without evidence not in done_missing_evidence queue", "ERROR")
        return False
    log(f"✓ Done task without evidence appears in done_missing_evidence queue")
    
    # 4. Test search by title
    log("4. Testing search by title (q parameter)")
    resp = requests.get(f"{API_BASE}/blackboard/tasks?q=Missing", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to search: {resp.status_code} {resp.text}", "ERROR")
        return False
    search_results = resp.json()
    if len(search_results) < 2:  # Should find at least our two "Missing" tasks
        log(f"✗ Search returned too few results: {len(search_results)}", "ERROR")
        return False
    log(f"✓ Search by title works: {len(search_results)} results for 'Missing'")
    
    # 5. GET /search endpoint
    log("5. GET /api/blackboard/search?queue=all")
    resp = requests.get(f"{API_BASE}/blackboard/search?queue=all", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to search: {resp.status_code} {resp.text}", "ERROR")
        return False
    search_data = resp.json()
    if "count" not in search_data or "tasks" not in search_data:
        log(f"✗ Search response missing required fields", "ERROR")
        return False
    log(f"✓ Search endpoint works: {search_data.get('count')} tasks")
    
    # 6. GET CSV export
    log("6. GET /api/blackboard/export/tasks.csv")
    resp = requests.get(f"{API_BASE}/blackboard/export/tasks.csv", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to export CSV: {resp.status_code} {resp.text}", "ERROR")
        return False
    if "text/csv" not in resp.headers.get("content-type", ""):
        log(f"✗ CSV export wrong content-type: {resp.headers.get('content-type')}", "ERROR")
        return False
    csv_content = resp.text
    if "Task ID" not in csv_content or "BB-" not in csv_content:
        log(f"✗ CSV content invalid", "ERROR")
        return False
    log(f"✓ CSV export works: {len(csv_content)} bytes")
    
    # 7. GET task export (JSON download)
    log(f"7. GET /api/blackboard/tasks/{task_ids[0]}/export")
    resp = requests.get(f"{API_BASE}/blackboard/tasks/{task_ids[0]}/export", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to export task: {resp.status_code} {resp.text}", "ERROR")
        return False
    if "application/json" not in resp.headers.get("content-type", ""):
        log(f"✗ Task export wrong content-type: {resp.headers.get('content-type')}", "ERROR")
        return False
    task_json = resp.json()
    if "task_id" not in task_json or "events" not in task_json:
        log(f"✗ Task export missing required fields", "ERROR")
        return False
    log(f"✓ Task export works: {task_json.get('task_id')}")
    
    log("✓ DERIVED QUEUES + STATS + EXPORT TESTS PASSED")
    return True

# ===================================================================
# D) SESSIONS
# ===================================================================
def test_sessions():
    """Test session creation, binding, listing, and ending."""
    global session_ids
    log("\n=== D) SESSIONS ===")
    
    # 1. POST /sessions
    log("1. POST /api/blackboard/sessions")
    resp = requests.post(f"{API_BASE}/blackboard/sessions", headers=headers(), json={
        "label": "Test Session 1",
        "agent": "agent-1"
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create session: {resp.status_code} {resp.text}", "ERROR")
        return False
    session = resp.json()
    session_id = session.get("session_id")
    if not session_id:
        log(f"✗ No session_id in response", "ERROR")
        return False
    session_ids.append(session_id)
    log(f"✓ Created session: {session_id}")
    
    # 2. Bind session to task
    log(f"2. POST /api/blackboard/tasks/{task_ids[0]}/bind-session")
    resp = requests.post(f"{API_BASE}/blackboard/tasks/{task_ids[0]}/bind-session", 
                        headers=headers(), 
                        json={"session_id": session_id})
    if resp.status_code != 200:
        log(f"✗ Failed to bind session: {resp.status_code} {resp.text}", "ERROR")
        return False
    bound_task = resp.json()
    if session_id not in bound_task.get("session_ids", []):
        log(f"✗ Session not in task's session_ids", "ERROR")
        return False
    log(f"✓ Bound session to task")
    
    # 3. GET /sessions (verify task_ids join)
    log("3. GET /api/blackboard/sessions")
    resp = requests.get(f"{API_BASE}/blackboard/sessions", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to get sessions: {resp.status_code} {resp.text}", "ERROR")
        return False
    sessions = resp.json()
    found_session = None
    for s in sessions:
        if s.get("session_id") == session_id:
            found_session = s
            break
    if not found_session:
        log(f"✗ Session not found in list", "ERROR")
        return False
    if task_ids[0] not in found_session.get("task_ids", []):
        log(f"✗ Task not in session's task_ids", "ERROR")
        return False
    log(f"✓ Session includes task_ids: {found_session.get('task_ids')}")
    
    # 4. POST /sessions/{id}/end
    log(f"4. POST /api/blackboard/sessions/{session_id}/end")
    resp = requests.post(f"{API_BASE}/blackboard/sessions/{session_id}/end", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to end session: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Session ended")
    
    # Verify session status is ended
    resp = requests.get(f"{API_BASE}/blackboard/sessions", headers=headers())
    sessions = resp.json()
    ended_session = None
    for s in sessions:
        if s.get("session_id") == session_id:
            ended_session = s
            break
    if ended_session and ended_session.get("status") != "ended":
        log(f"✗ Session status not 'ended': {ended_session.get('status')}", "ERROR")
        return False
    log(f"✓ Session status is 'ended'")
    
    log("✓ SESSIONS TESTS PASSED")
    return True

# ===================================================================
# E) AGENT WRITE-API (X-API-Key)
# ===================================================================
def test_agent_api():
    """Test agent write-API with X-API-Key authentication."""
    global api_key
    log("\n=== E) AGENT WRITE-API (X-API-Key) ===")
    
    # 1. POST /api-keys (create key)
    log("1. POST /api/blackboard/api-keys")
    resp = requests.post(f"{API_BASE}/blackboard/api-keys", headers=headers(), json={
        "name": "ci-agent"
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create API key: {resp.status_code} {resp.text}", "ERROR")
        return False
    key_data = resp.json()
    api_key = key_data.get("key")
    if not api_key or not api_key.startswith("bbk_"):
        log(f"✗ Invalid API key: {api_key}", "ERROR")
        return False
    key_id = key_data.get("key_id")
    prefix = key_data.get("prefix")
    log(f"✓ Created API key: {prefix}... (key_id: {key_id})")
    
    # 2. GET /api-keys (verify key_hash and raw key not present)
    log("2. GET /api/blackboard/api-keys")
    resp = requests.get(f"{API_BASE}/blackboard/api-keys", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to list API keys: {resp.status_code} {resp.text}", "ERROR")
        return False
    keys = resp.json()
    found_key = None
    for k in keys:
        if k.get("key_id") == key_id:
            found_key = k
            break
    if not found_key:
        log(f"✗ API key not found in list", "ERROR")
        return False
    if "key_hash" in found_key or "key" in found_key:
        log(f"✗ key_hash or raw key present in list response", "ERROR")
        return False
    log(f"✓ API key listed (key_hash and raw key not exposed)")
    
    # 3. POST /ingest/tasks with X-API-Key
    log("3. POST /api/blackboard/ingest/tasks (with X-API-Key)")
    resp = requests.post(f"{API_BASE}/blackboard/ingest/tasks", 
                        headers=api_key_headers(), 
                        json={
                            "title": "Agent Task 1",
                            "agent": "botA",
                            "priority": "high",
                            "acceptance_criteria": ["Agent criterion"]
                        })
    if resp.status_code != 200:
        log(f"✗ Failed to create task via ingest: {resp.status_code} {resp.text}", "ERROR")
        return False
    agent_task = resp.json()
    agent_task_id = agent_task.get("task_id")
    task_ids.append(agent_task_id)
    created_by = agent_task.get("created_by", {})
    if created_by.get("type") != "agent":
        log(f"✗ Task not created by agent: {created_by}", "ERROR")
        return False
    log(f"✓ Created task via ingest: {agent_task_id}, created_by.type=agent")
    
    # 4. GET /ingest/tasks/{id} with X-API-Key
    log(f"4. GET /api/blackboard/ingest/tasks/{agent_task_id} (with X-API-Key)")
    resp = requests.get(f"{API_BASE}/blackboard/ingest/tasks/{agent_task_id}", 
                       headers=api_key_headers())
    if resp.status_code != 200:
        log(f"✗ Failed to get task via ingest: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Retrieved task via ingest")
    
    # 5. POST /ingest/tasks/{id}/checkpoints with X-API-Key
    log(f"5. POST /api/blackboard/ingest/tasks/{agent_task_id}/checkpoints (with X-API-Key)")
    resp = requests.post(f"{API_BASE}/blackboard/ingest/tasks/{agent_task_id}/checkpoints", 
                        headers=api_key_headers(), 
                        json={"type": "progress", "body": "Agent checkpoint"})
    if resp.status_code != 200:
        log(f"✗ Failed to add checkpoint via ingest: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Added checkpoint via ingest")
    
    # 6. POST /ingest/tasks/{id}/signals with X-API-Key
    log(f"6. POST /api/blackboard/ingest/tasks/{agent_task_id}/signals (with X-API-Key)")
    resp = requests.post(f"{API_BASE}/blackboard/ingest/tasks/{agent_task_id}/signals", 
                        headers=api_key_headers(), 
                        json={"type": "help", "body": "Agent needs help"})
    if resp.status_code != 200:
        log(f"✗ Failed to add signal via ingest: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Added signal via ingest")
    
    # 7. POST /ingest/tasks/{id}/closeout with X-API-Key
    log(f"7. POST /api/blackboard/ingest/tasks/{agent_task_id}/closeout (with X-API-Key)")
    resp = requests.post(f"{API_BASE}/blackboard/ingest/tasks/{agent_task_id}/closeout", 
                        headers=api_key_headers(), 
                        json={
                            "result": "Agent completed task",
                            "outcome": "success",
                            "evidence_refs": ["https://agent.example.com/evidence"]
                        })
    if resp.status_code != 200:
        log(f"✗ Failed to closeout via ingest: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ Closed out task via ingest")
    
    # 8. Test invalid API key (should 401)
    log("8. Testing invalid API key (should 401)")
    resp = requests.post(f"{API_BASE}/blackboard/ingest/tasks", 
                        headers={"X-API-Key": "bbk_invalid"}, 
                        json={"title": "Test"})
    if resp.status_code != 401:
        log(f"✗ Expected 401 for invalid key, got {resp.status_code}", "ERROR")
        return False
    log(f"✓ Invalid API key returns 401")
    
    # 9. Test missing API key (should 401)
    log("9. Testing missing API key (should 401)")
    resp = requests.post(f"{API_BASE}/blackboard/ingest/tasks", 
                        json={"title": "Test"})
    if resp.status_code != 401:
        log(f"✗ Expected 401 for missing key, got {resp.status_code}", "ERROR")
        return False
    log(f"✓ Missing API key returns 401")
    
    # 10. DELETE /api-keys/{key_id} (revoke)
    log(f"10. DELETE /api/blackboard/api-keys/{key_id}")
    resp = requests.delete(f"{API_BASE}/blackboard/api-keys/{key_id}", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to revoke API key: {resp.status_code} {resp.text}", "ERROR")
        return False
    log(f"✓ API key revoked")
    
    # 11. Test revoked key (should 401)
    log("11. Testing revoked API key (should 401)")
    resp = requests.post(f"{API_BASE}/blackboard/ingest/tasks", 
                        headers=api_key_headers(), 
                        json={"title": "Test"})
    if resp.status_code != 401:
        log(f"✗ Expected 401 for revoked key, got {resp.status_code}", "ERROR")
        return False
    log(f"✓ Revoked API key returns 401")
    
    log("✓ AGENT WRITE-API TESTS PASSED")
    return True

# ===================================================================
# F) LINKING (low priority)
# ===================================================================
def test_linking():
    """Test linking tasks to tools/incidents."""
    global tool_id
    log("\n=== F) LINKING ===")
    
    # 1. Create a tool first
    log("1. POST /api/tools (create a tool)")
    
    # Get valid use_case_category from options
    resp = requests.get(f"{API_BASE}/options", headers=headers())
    if resp.status_code != 200:
        log(f"✗ Failed to get options: {resp.status_code} {resp.text}", "ERROR")
        return False
    options = resp.json()
    use_cases = options.get("use_cases", [])
    if not use_cases:
        log(f"✗ No use_cases in options", "ERROR")
        return False
    use_case = use_cases[0]
    
    resp = requests.post(f"{API_BASE}/tools", headers=headers(), json={
        "name": "OpenAI GPT",
        "vendor": "OpenAI",
        "use_case_category": use_case,
        "use_case_description": "AI text generation"
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create tool: {resp.status_code} {resp.text}", "ERROR")
        return False
    tool = resp.json()
    tool_id = tool.get("tool_id")
    log(f"✓ Created tool: {tool_id}")
    
    # 2. Create task with linked_tool_id
    log(f"2. POST /api/blackboard/tasks (with linked_tool_id={tool_id})")
    resp = requests.post(f"{API_BASE}/blackboard/tasks", headers=headers(), json={
        "title": "Task Linked to Tool",
        "linked_tool_id": tool_id
    })
    if resp.status_code != 200:
        log(f"✗ Failed to create linked task: {resp.status_code} {resp.text}", "ERROR")
        return False
    linked_task = resp.json()
    linked_task_id = linked_task.get("task_id")
    task_ids.append(linked_task_id)
    
    # 3. Verify linked_tool_name is resolved
    linked_tool_name = linked_task.get("linked_tool_name")
    if linked_tool_name != "OpenAI GPT":
        log(f"✗ linked_tool_name not resolved correctly: {linked_tool_name}", "ERROR")
        return False
    log(f"✓ Task linked to tool, linked_tool_name resolved: {linked_tool_name}")
    
    log("✓ LINKING TESTS PASSED")
    return True

# ===================================================================
# MAIN
# ===================================================================
def main():
    """Run all tests."""
    log("=" * 60)
    log("BLACKBOARD BACKEND TEST SUITE")
    log("=" * 60)
    
    # Setup
    if not register_or_login():
        log("✗ SETUP FAILED", "ERROR")
        sys.exit(1)
    
    # Run tests
    results = []
    
    results.append(("A) Entitlement Gating", test_entitlement_gating()))
    results.append(("B) Task Lifecycle + Events", test_task_lifecycle()))
    results.append(("C) Derived Queues + Stats + Export", test_derived_queues_stats_export()))
    results.append(("D) Sessions", test_sessions()))
    results.append(("E) Agent Write-API", test_agent_api()))
    results.append(("F) Linking", test_linking()))
    
    # Summary
    log("\n" + "=" * 60)
    log("TEST SUMMARY")
    log("=" * 60)
    
    passed = 0
    failed = 0
    for name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        log(f"{status}: {name}")
        if result:
            passed += 1
        else:
            failed += 1
    
    log("=" * 60)
    log(f"TOTAL: {passed} passed, {failed} failed")
    log("=" * 60)
    
    if failed > 0:
        sys.exit(1)
    else:
        log("✓ ALL TESTS PASSED")
        sys.exit(0)

if __name__ == "__main__":
    main()
