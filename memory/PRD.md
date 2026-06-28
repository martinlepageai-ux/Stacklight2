# Stacklight — Product Requirements Document

## Original Problem Statement
Stacklight is an **AI Use Registry and Continuous Compliance Evidence Platform**. It is the operational layer between an organization's AI policy and AI practice: every AI tool is registered, risk-scored, and approved through a structured workflow, generating a continuous, audit-ready evidence trail. Primary buyers: CCO, General Counsel, CRO, CISO in regulated industries (financial-services beachhead). It is NOT a policy-writing tool or ML model monitor — it generates the *proof* that governance is being followed.

## User Choices (gathered at kickoff)
- Web app · Auth: **both** JWT email/password + Emergent Google OAuth · **Full MVP** scope · In-app notifications only (email later) · **PDF + CSV** export · Start empty (no seed data).

## Architecture
- **Backend**: FastAPI (`/app/backend`) split into `server.py` (routes), `auth.py` (unified session auth), `risk_engine.py` (rule-based scoring + regulatory mapping), `pdf_export.py` (reportlab), `models.py`, `database.py`. All routes under `/api`. MongoDB via Motor (UUID ids, `_id` projected out).
- **Frontend**: React + CRACO + Tailwind + shadcn/ui (`/app/frontend/src`). Dark sidebar + light workspace ("Swiss/high-contrast" design). Auth via Bearer token in `localStorage('stacklight_token')`.
- **Auth**: unified `user_sessions` token model — both email/password and Google OAuth issue a `session_token` returned in body + httpOnly cookie; SPA uses Bearer header.

## User Personas
- CCO / General Counsel / CRO (buyers, evidence consumers) · Compliance manager / risk analyst (operators) · CISO (initiator) · Business-unit lead / PM / procurement (intake & approvals).

## Core Requirements (static)
1. AI Use Registry with automated 5-dimension risk classification (Low/Medium/High/Prohibited).
2. Risk-tiered approval workflow (auto-approve Low, route Medium, multi-sign-off High, auto-decline Prohibited) with timestamped accountability + conditions.
3. Continuous compliance evidence (periodic reviews, incident logging, per-tool evidence chain, exportable package).
4. Regulatory posture dashboard (EU AI Act Annex III + Art. 9–15, NIST AI RMF, HIPAA/LL144/FS flags).
5. AI vendor risk scorecard (12-question scored assessment).

## Implemented (2026-06-26)
- ✅ Email/password + Google OAuth auth, org creation, invite-based onboarding, RBAC (admin/compliance_manager/reviewer/business_user).
- ✅ 4-step intake form → rule-based risk scoring across 5 dimensions + EU AI Act / NIST / sectoral mapping.
- ✅ Tier-based approval routing + reviewer decision (approve/decline/request changes) with conditions, checklist, notes.
- ✅ Tool detail: risk radar, registration, editable EU Article & NIST documentation status, evidence-chain timeline.
- ✅ Incidents (incl. shadow-AI / unregistered) with response workflow; periodic reviews with completion + reschedule.
- ✅ Vendor scorecard (score 0-100 + rating). Regulatory posture dashboard. Dashboard with stats/donut/activity. In-app notifications.
- ✅ Exports: per-tool PDF evidence package, org PDF governance summary, org CSV inventory.

## Security hardening (added post-launch)
- ✅ Fixed self-restoring seeded admin (removed auto-seed) and regex ReDoS on search; Bearer-first auth; pinned CORS.
- ✅ Auth rate limiting: per-account login lockout (IP-independent, 8 fails → 15 min), per-IP auth throttle, register cap (MongoDB sliding-window, no Redis).
- ✅ One-time first-run setup flow (`/api/auth/setup-status` + `/api/auth/setup`, `/setup` page) — no shipped default credentials.
- ✅ Authenticated change-password (Team → Security card; revokes other sessions; Google users can set a password).
- ✅ Forgot/reset-password via **Resend** (real email): `/forgot-password` + `/reset-password` pages, 1-hour single-use tokens, anti-enumeration, session revocation on reset.
- ✅ Verified: 40/40 backend tests pass across all iterations; frontend flows verified by testing agent.

## Backlog (Phase 2 — not built)
- **P1**: Real email notifications (SendGrid/Resend); Slack webhook integration; demo/sample-data environment across 3 industries.
- **P1**: Split `server.py` into per-domain routers; admin purge/test-cleanup endpoint.
- **P2**: SSO/SCIM, API access, browser extension for shadow-AI detection, AI-assisted classification, ML model monitoring, trial/billing & pricing page, advanced multi-framework mapping.

## Next Action Items
1. (Optional) Add real email + Slack notifications and a one-click demo dataset.
2. (Optional) Harden CORS fallback and refactor backend into routers.
3. Gather user feedback on risk-scoring thresholds and approval routing before deepening Phase 2.

## Blackboard add-on — `if.blackboard` (2026-06-27)
- **What**: New premium module — an append-only **coordination-evidence ledger** for AI-agent task work, inspired by the InfraFabric `if.blackboard` spec. Built natively on MongoDB (no external dependency); designed so a real InfraFabric API can sync later.
- **Backend** (`/app/backend/blackboard.py`, mounted at `/api/blackboard`): tasks (`BB-####` ids via per-org counter), session binding, typed checkpoints (progress / last_verified / next_step / trap / open_question / artifact_ref), signals (blocker / help / escalation / verification / note), artifact refs, intent-vs-result, closeout sealed with **SHA-256 result hash**. Append-only `bb_events` log; `bb_tasks`/`bb_sessions` projections carry pre-computed derived flags. Derived **debt queues**: ready / missing-context / missing-DoD / done-missing-evidence + task↔session join. Search + CSV/JSON export. **Agent write-API** via `X-API-Key` (`/ingest/*`). Tasks can link to existing tools/incidents; escalation/blocker signals surface as in-app notifications.
- **Gating**: org-level entitlement `org.features.blackboard` (default OFF). Admin toggles via `POST /api/blackboard/entitlement` (simulated "upgrade"; Stripe can plug in later). Gated endpoints return **402** when disabled.
- **Frontend**: `pages/Blackboard.jsx` (upsell gate → board with stat strip, queue tabs, search, sessions view, New-Task dialog, admin Settings dialog for API keys) + `pages/BlackboardTask.jsx` (full task detail with DoD checkboxes, checkpoint timeline, signals, artifacts, closeout+hash, session binding, event log). Nav item shows a **PRO** badge.
- **Status**: Backend 6/6 test areas passed (entitlement, lifecycle, queues/stats/export, sessions, agent API, linking). Frontend built and visually verified; automated frontend test pending user go-ahead.
- **Env note**: container had lost `.env` files; recreated `/app/backend/.env` (MONGO_URL, DB_NAME=stacklight, FRONTEND_URL) and `/app/frontend/.env` (REACT_APP_BACKEND_URL). DB starts empty.

## Prooflight "Proof Desk" upgrade (2026-06-27, from synthesis IF-3845)
- **Rebranded** the in-app surface from "Blackboard" to **Prooflight — the Proof Desk** (API paths stay `/api/blackboard`). Hero: *"Reconstruct AI-assisted work from instruction to proof packet."* Copy respects the safe-language list (no "compliance platform", "tamper-proof", "governance SaaS").
- **Tamper-evidence**: `append_event` now builds a per-task **SHA-256 hash chain** (`idx`+`prev_hash`+`hash`); proof packet reports integrity `{total, chained, intact, head}`.
- **Confidence classes** on every evidence item — `replay-verified / signed-only / witnessed / inferred / not-claimed` — auto-assigned by rules with **manual override** (`PATCH /tasks/{id}/confidence`).
- **Claim Boundary** per task (`verified / design_partner / roadmap / not_claimed`) — `PUT /tasks/{id}/claim-boundary`; editable on the task and shown in the packet.
- **Proof Packet** (`GET /tasks/{id}/proof-packet` + `.json` + `.pdf` via reportlab `proof_packet_pdf.py`): assembled instruction→proof bundle (authorization, scope, session lineage, acceptance, checkpoints, signals, confidence-graded evidence, claim boundary, integrity, events, disclaimer). In-app dialog with PDF/JSON download.
- **Status**: Backend Proof Desk 6/6 areas passed (hash chain, confidence auto+override, claim boundary, packet JSON+PDF, gating/auth, regression). Frontend built + visually verified (board, detail, proof packet dialog).

## if.rook harness alignment (2026-06-27, specs 5001 + 5002)
- Aligned Prooflight to the Rook harness integration contract: positioned in-app as **Module 1 — the proof desk** inside a governed agent harness (alongside if.context / if.switchboard / if.trace), keeping the "Prooflight" brand wrapper (open naming decision).
- **Canonical proof packet**: added `product_id` (`if.blackboard`), `artifact_kind` (`proof_packet`), `generated_utc`, `tenant_id`/`workspace_id`/`project_id`, `receipts[]` (closeout SHA-256 + event-chain head), `access_log_summary[]`, `redactions[]`; authorization now carries `principal_id`/`agent_id`/`sid`/`source_harness`.
- **6 canonical confidence classes** (snake_case): `replay_verified / signed_only / witnessed / operator_recorded / inferred / not_claimed` with updated auto-rules + manual override.
- **Access log**: every proof-packet view/export recorded (`bb_access_log`) and summarized in the packet (P0 item).
- **Agent ingest** aligned to the harness event contract: optional `agent_id / sid / principal_id / source_harness` + `idempotency_key` dedupe (`bb_idempotency`).
- **Status**: Backend alignment 5/5 areas passed. Frontend (canonical strip, operator-recorded class, receipts + access log in the packet, harness-context copy) built + visually verified.

## IF-3857 Blackboard Governance v1 contract conformance — Phase 1 (2026-06-28)
- **Goal**: Align Prooflight/Proof Desk **to the letter** with the `if3857-blackboard-governance-user-guide-pack-v1` bundle. API paths stay `/api/blackboard` + `bb_` collections; the v1 contract is the authoritative event/proof substrate.
- **Authoritative verifier**: ported `if_blackboard_governance_contracts.py` verbatim → `/app/backend/governance_contracts.py` (Draft202012Validator schema checks + deterministic canonical SHA-256 bindings). Single source of truth — no looser parallel contract. v1 JSON schemas live in `/app/backend/governance_schemas/`.
- **Proof Packet v1** (`GET /tasks/{id}/proof-packet.json`): emits `if.blackboard.proof_packet.v1` that PASSES the verifier — `event_range`, `hash_chain_root`, `claim_boundary.summary` (canonical 7), `blocked_claims` (incl. mandatory semantic-correctness boundary), `redaction_manifest.manifest_sha256`, `non_claims` (incl. semantic-correctness), `integrity.packet_sha256`.
- **Event Envelope v1**: `serialize_chain_v1()` serializes append-only events to `if.blackboard.governance_event.v1` with full tenant/workspace/project/task/session/agent/principal scope, `transport_attestation` (managed_edge / https_api), `integrity` (hash_bound), canonical `event_hash`/`prev_hash` chain, and `idempotency_key`. Exposed at `GET /tasks/{id}/events.v1` (each validated).
- **Canonical claim classes**: `verified / claimed / inferred / stale / missing / blocked / not_claimed` everywhere (evidence confidence == claim-confidence). Legacy labels (`replay_verified`/`witnessed`/…) migrate on read and are rejected on write (400). Frontend `BB_CONFIDENCE` updated to the canonical 7.
- **Integrity model**: **hash-bound** (deterministic SHA-256, no keys). Shape carries optional signature/receipt slots so `signed` / `signed_and_receipted` can be added later without changing event/packet shapes.
- **Self-test surface**: `GET /contracts/selftest` (verifier positive+negative smoke), `POST /contracts/validate` (validate posted event/packet).
- **UI**: ProofPacketDialog renders a **"Proof Packet v1 — Contract Truth"** panel (`data-testid=bb-packet-v1`): contract-valid badge, integrity class, event range, canonical claim-boundary summary chips, blocked claims, redaction manifest + manifest_sha256, packet/chain-root seals, explicit non-claims. PDF gains a matching v1 section.
- **Status**: ✅ **Phase 1 complete & verified** — 13/13 backend contract tests + 6/6 frontend UI assertions pass (`/app/backend/tests/test_blackboard_v1.py`, iteration_6.json). No regressions (ingest/idempotency/gating/existing endpoints green).
- **Next (Phase 2 — NOT built)**: the `/v1` capability API parity layer from contract 5008 — `POST /v1/risk/evaluations` (5-dim), `/v1/approvals`, `/v1/claim-boundaries/evaluate`, `/v1/evidence/sanitize`, `/v1/access-log`, `/v1/signatures/verify`, `/v1/regulatory/*`, `/v1/incidents`, `/v1/reviews`, `/v1/vendors`, `/v1/templates/*`, `/v1/exports/*` — each writing a durable Blackboard event into this v1 substrate. Optional later: Ed25519 `signed`/`signed_and_receipted` integrity.
