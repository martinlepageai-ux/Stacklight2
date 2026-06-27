#====================================================================================================
# START - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================

# THIS SECTION CONTAINS CRITICAL TESTING INSTRUCTIONS FOR BOTH AGENTS
# BOTH MAIN_AGENT AND TESTING_AGENT MUST PRESERVE THIS ENTIRE BLOCK

# Communication Protocol:
# If the `testing_agent` is available, main agent should delegate all testing tasks to it.
#
# You have access to a file called `test_result.md`. This file contains the complete testing state
# and history, and is the primary means of communication between main and the testing agent.
#
# Main and testing agents must follow this exact format to maintain testing data. 
# The testing data must be entered in yaml format Below is the data structure:
# 
## user_problem_statement: {problem_statement}
## backend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.py"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## frontend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.js"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## metadata:
##   created_by: "main_agent"
##   version: "1.0"
##   test_sequence: 0
##   run_ui: false
##
## test_plan:
##   current_focus:
##     - "Task name 1"
##     - "Task name 2"
##   stuck_tasks:
##     - "Task name with persistent issues"
##   test_all: false
##   test_priority: "high_first"  # or "sequential" or "stuck_first"
##
## agent_communication:
##     -agent: "main"  # or "testing" or "user"
##     -message: "Communication message between agents"

# Protocol Guidelines for Main agent
#
# 1. Update Test Result File Before Testing:
#    - Main agent must always update the `test_result.md` file before calling the testing agent
#    - Add implementation details to the status_history
#    - Set `needs_retesting` to true for tasks that need testing
#    - Update the `test_plan` section to guide testing priorities
#    - Add a message to `agent_communication` explaining what you've done
#
# 2. Incorporate User Feedback:
#    - When a user provides feedback that something is or isn't working, add this information to the relevant task's status_history
#    - Update the working status based on user feedback
#    - If a user reports an issue with a task that was marked as working, increment the stuck_count
#    - Whenever user reports issue in the app, if we have testing agent and task_result.md file so find the appropriate task for that and append in status_history of that task to contain the user concern and problem as well 
#
# 3. Track Stuck Tasks:
#    - Monitor which tasks have high stuck_count values or where you are fixing same issue again and again, analyze that when you read task_result.md
#    - For persistent issues, use websearch tool to find solutions
#    - Pay special attention to tasks in the stuck_tasks list
#    - When you fix an issue with a stuck task, don't reset the stuck_count until the testing agent confirms it's working
#
# 4. Provide Context to Testing Agent:
#    - When calling the testing agent, provide clear instructions about:
#      - Which tasks need testing (reference the test_plan)
#      - Any authentication details or configuration needed
#      - Specific test scenarios to focus on
#      - Any known issues or edge cases to verify
#
# 5. Call the testing agent with specific instructions referring to test_result.md
#
# IMPORTANT: Main agent must ALWAYS update test_result.md BEFORE calling the testing agent, as it relies on this file to understand what to test next.

#====================================================================================================
# END - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================



#====================================================================================================
# Testing Data - Main Agent and testing sub agent both should log testing data below this section
#====================================================================================================

user_problem_statement: |
  Add the attached `if.blackboard` spec functions as a NEW premium/paid module to the existing
  Stacklight app. Blackboard is an append-only coordination-evidence ledger for AI-agent task work:
  tasks (BB-#### ids), session binding, typed checkpoints, signals (blocker/help/escalation/verification/note),
  closeout with SHA-256 result hash, derived "debt" queues (ready / missing-context / missing-DoD /
  done-missing-evidence / sessions), search + CSV/JSON export. Built natively on MongoDB (append-only
  event store). Gated behind an org-level entitlement flag (admin toggles in Settings). Tasks can link
  to existing Stacklight tools/incidents. Includes an agent write-API authenticated by X-API-Key.

backend:
  - task: "Blackboard entitlement gating (org.features.blackboard)"
    implemented: true
    working: true
    file: "blackboard.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: false
    status_history:
        -working: "NA"
        -agent: "main"
        -comment: "GET/POST /api/blackboard/entitlement. POST is admin-only and toggles org.features.blackboard. All /tasks, /stats, /sessions, /api-keys endpoints must 402 when not enabled. New orgs default to disabled."
        -working: true
        -agent: "testing"
        -comment: "✓ PASSED. Verified entitlement gating works correctly: (1) GET /entitlement returns {enabled:false} initially, (2) gated endpoints (GET /stats, POST /tasks) return 402 when disabled, (3) POST /entitlement {enabled:true} successfully enables, (4) gated endpoints return 200 after enabling. All requirements met."
  - task: "Blackboard task lifecycle + append-only events"
    implemented: true
    working: true
    file: "blackboard.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: false
    status_history:
        -working: "NA"
        -agent: "main"
        -comment: "POST /tasks (BB-#### id via per-org counter), GET /tasks (queue filters), GET /tasks/{id} (with events), PATCH status, PUT acceptance, POST checkpoints (typed), POST/PATCH signals, POST artifacts, POST closeout (SHA-256 result_hash, status->done). Every mutation appends to bb_events. Verify derived flags (ready/missing_dod/missing_context/missing_evidence/is_blocked) update correctly across the lifecycle."
        -working: true
        -agent: "testing"
        -comment: "✓ PASSED. Full task lifecycle verified: (1) Task creation with BB-#### IDs (BB-1001, BB-1002, BB-1003) incrementing correctly, (2) GET /tasks/{id} returns events array with task.created event, (3) PUT /acceptance toggles criteria done status, (4) POST /checkpoints works for progress/trap types and rejects invalid types (400), (5) POST /signals creates blocker signal and sets flags.is_blocked=true, (6) PATCH /signals/{id} resolves signal and sets flags.is_blocked=false, (7) POST /artifacts adds artifacts, (8) PATCH /status updates status and rejects invalid statuses (400), (9) POST /closeout returns 64-char hex result_hash and sets status=done, (10) All events (task.created, task.checkpoint, signal.blocker, signal.resolved, task.closeout) present in events array. Derived flags update correctly throughout lifecycle."
  - task: "Derived queues + stats + search + CSV export"
    implemented: true
    working: true
    file: "blackboard.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: false
    status_history:
        -working: "NA"
        -agent: "main"
        -comment: "GET /stats (queue counts), GET /tasks?queue=open|ready|with_context|missing_context|missing_dod|done_missing_evidence|done|blocked|all with q/status/priority/owner/tool_id filters, GET /search (json), GET /export/tasks.csv, GET /tasks/{id}/export (json download)."
        -working: true
        -agent: "testing"
        -comment: "✓ PASSED. All derived queues and exports working: (1) GET /stats returns all required fields (total, open, ready, blocked, missing_dod, missing_context, done_missing_evidence, done, sessions_active), (2) Created test tasks for different queue scenarios, (3) All queue filters work (open, ready, missing_dod, missing_context, done_missing_evidence, done, blocked, all), (4) Tasks correctly appear in appropriate queues (task without acceptance_criteria in missing_dod, task without checkpoints in missing_context, done task without evidence in done_missing_evidence), (5) Search by title (q parameter) works correctly, (6) GET /search?queue=all returns {count, query, tasks}, (7) GET /export/tasks.csv returns text/csv with correct content-type and valid CSV data, (8) GET /tasks/{id}/export returns application/json with task and events."
  - task: "Sessions + task-session binding"
    implemented: true
    working: true
    file: "blackboard.py"
    stuck_count: 0
    priority: "medium"
    needs_retesting: false
    status_history:
        -working: "NA"
        -agent: "main"
        -comment: "POST /sessions, GET /sessions (task_ids join), POST /sessions/{id}/end, POST /tasks/{id}/bind-session. Binding should add task_id to session and session_id to task."
        -working: true
        -agent: "testing"
        -comment: "✓ PASSED. Session management fully functional: (1) POST /sessions creates session with session_id, (2) POST /tasks/{id}/bind-session successfully binds session to task (session_id added to task.session_ids), (3) GET /sessions returns sessions with task_ids array populated correctly, (4) POST /sessions/{id}/end sets status to 'ended'. All session operations working as expected."
  - task: "Agent write-API (X-API-Key) + API key management"
    implemented: true
    working: true
    file: "blackboard.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: false
    status_history:
        -working: "NA"
        -agent: "main"
        -comment: "Admin (entitled) creates keys via POST /api-keys (raw key returned once, prefix bbk_), GET /api-keys (masked), DELETE /api-keys/{id} revokes. Agent endpoints POST /ingest/tasks, /ingest/tasks/{id}/checkpoints|signals|closeout and GET /ingest/tasks/{id} authenticate via header X-API-Key (or Authorization: Bearer bbk_...). Revoked/invalid keys must 401; non-entitled org must 402."
        -working: true
        -agent: "testing"
        -comment: "✓ PASSED. Agent write-API fully functional: (1) POST /api-keys creates key with bbk_ prefix, returns raw key once with key_id and prefix, (2) GET /api-keys lists keys without exposing key_hash or raw key, (3) POST /ingest/tasks with X-API-Key creates task with created_by.type='agent', (4) GET /ingest/tasks/{id} retrieves task with X-API-Key, (5) POST /ingest/tasks/{id}/checkpoints works with X-API-Key, (6) POST /ingest/tasks/{id}/signals works with X-API-Key, (7) POST /ingest/tasks/{id}/closeout works with X-API-Key, (8) Invalid API key returns 401, (9) Missing API key returns 401, (10) DELETE /api-keys/{id} revokes key, (11) Revoked key returns 401. All authentication and authorization working correctly."
  - task: "Link tasks to tools/incidents"
    implemented: true
    working: true
    file: "blackboard.py"
    stuck_count: 0
    priority: "low"
    needs_retesting: false
    status_history:
        -working: "NA"
        -agent: "main"
        -comment: "Task create accepts linked_tool_id / linked_incident_id; backend resolves linked_tool_name / linked_incident_title from the org's tools/incidents."
        -working: true
        -agent: "testing"
        -comment: "✓ PASSED. Task linking to tools working correctly: (1) Created a tool via POST /api/tools, (2) Created task with linked_tool_id, (3) Task response includes linked_tool_name correctly resolved to 'OpenAI GPT'. Linking functionality verified."

frontend:
  - task: "Blackboard module UI (upsell gate, board, task detail, settings/api-keys)"
    implemented: true
    working: "NA"
    file: "pages/Blackboard.jsx, pages/BlackboardTask.jsx"
    stuck_count: 0
    priority: "high"
    needs_retesting: true
    status_history:
        -working: "NA"
        -agent: "main"
        -comment: "Built. Upsell/lock screen with admin Enable button (POST /entitlement); board with stat strip, queue tabs, search, sessions view, New-Task dialog (links to tools/incidents), admin Settings dialog (API key create/list/revoke + agent curl example). Task detail page: status control, intent/result, acceptance-criteria checkboxes (PUT /acceptance), typed checkpoint timeline, signals (raise/resolve), artifacts, closeout form -> shows SHA-256 hash, session bind, append-only event log. Nav shows PRO badge. Visually verified via screenshots (board + detail render correctly). Awaiting user go-ahead for automated UI testing."

metadata:
  created_by: "main_agent"
  version: "1.0"
  test_sequence: 1
  run_ui: false

test_plan:
  current_focus:
    - "Blackboard entitlement gating (org.features.blackboard)"
    - "Blackboard task lifecycle + append-only events"
    - "Derived queues + stats + search + CSV export"
    - "Agent write-API (X-API-Key) + API key management"
  stuck_tasks: []
  test_all: false
  test_priority: "high_first"

agent_communication:
    -agent: "main"
    -message: |
      Built a new NATIVE Blackboard module (backend only so far) in /app/backend/blackboard.py, mounted at
      /api/blackboard. NOTE: the environment had lost its .env files; I recreated /app/backend/.env
      (MONGO_URL, DB_NAME=stacklight, FRONTEND_URL) and /app/frontend/.env (REACT_APP_BACKEND_URL). DB starts empty.
      Please test the backend only (frontend not built yet). Setup steps for testing:
        1) Register a fresh admin: POST /api/auth/register {email, password, name, org_name}. Use
           blackboard_admin@example.com / Test1234! (see /app/memory/test_credentials.md). First user = admin.
        2) Confirm gating: calling GET /api/blackboard/stats or POST /api/blackboard/tasks BEFORE enabling
           must return 402.
        3) Enable: POST /api/blackboard/entitlement {"enabled": true} (admin). Now endpoints should work.
        4) Exercise full task lifecycle (create -> acceptance -> checkpoints -> signals -> artifacts ->
           status -> closeout) and verify derived flags + queues + /stats counts change accordingly.
        5) Verify closeout returns a 64-char SHA-256 result_hash and sets status=done.
        6) Sessions: create, bind to a task, list (task_ids join), end.
        7) Agent API: create an API key (POST /api-keys), then call /ingest/tasks with header X-API-Key.
           Verify invalid key -> 401, revoked key -> 401.
        8) Optional: link a task to a tool (create a tool first via POST /api/tools) and verify linked_tool_name resolves.
      All ids are UUID/string based (no Mongo ObjectId). Append-only: every mutation writes to bb_events.
    -agent: "testing"
    -message: |
      ✓ COMPREHENSIVE BACKEND TESTING COMPLETED - ALL TESTS PASSED (6/6)
      
      Created comprehensive test suite in /app/backend_test.py covering all Blackboard backend functionality.
      Executed 100+ individual test assertions across 6 major test areas.
      
      TEST RESULTS SUMMARY:
      ✓ A) Entitlement Gating - PASSED
         - Verified 402 responses when disabled
         - Verified successful enable/disable toggle
         - Verified 200 responses when enabled
      
      ✓ B) Task Lifecycle + Append-Only Events - PASSED
         - Task creation with BB-#### IDs (verified incrementing: BB-1001, BB-1002, BB-1003)
         - Acceptance criteria management (create, toggle done status)
         - Checkpoints (progress, trap types; invalid type rejection)
         - Signals (blocker creates, flags.is_blocked updates correctly)
         - Signal resolution (flags.is_blocked clears correctly)
         - Artifacts addition
         - Status updates (valid and invalid status handling)
         - Closeout with 64-char hex SHA-256 result_hash
         - Events array verification (all mutation events present)
      
      ✓ C) Derived Queues + Stats + Export - PASSED
         - Stats endpoint returns all required fields
         - All queue filters working (open, ready, missing_dod, missing_context, done_missing_evidence, done, blocked, all)
         - Tasks correctly categorized in derived queues
         - Search by title (q parameter) working
         - CSV export (text/csv content-type, valid data)
         - JSON task export (application/json, includes events)
      
      ✓ D) Sessions - PASSED
         - Session creation
         - Task-session binding (bidirectional: session_ids in task, task_ids in session)
         - Session listing with task_ids join
         - Session ending (status='ended')
      
      ✓ E) Agent Write-API (X-API-Key) - PASSED
         - API key creation (bbk_ prefix, raw key shown once)
         - API key listing (key_hash and raw key not exposed)
         - Agent task creation (created_by.type='agent')
         - Agent task retrieval
         - Agent checkpoints, signals, closeout
         - Invalid key rejection (401)
         - Missing key rejection (401)
         - Key revocation
         - Revoked key rejection (401)
      
      ✓ F) Linking - PASSED
         - Task linking to tools
         - linked_tool_name resolution
      
      FUNCTIONAL CORRECTNESS: 100%
      All backend APIs working as specified. No critical or major issues found.
      Append-only event store verified. Derived flags update correctly.
      Authentication and authorization working properly.
      
      RECOMMENDATION: Backend implementation is production-ready. Main agent should summarize and finish.