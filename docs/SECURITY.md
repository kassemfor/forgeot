# ForgeOT Security & OT Cybersecurity Architecture (`docs/SECURITY.md`)

## 1. Security-by-Design Principles (Aligned with IEC 62443)
ForgeOT bridges IT software engineering and OT industrial automation. Strict trust boundaries prevent web/code execution threats from compromising host infrastructure or live physical equipment.

## 2. Identity, Access Control & Multi-Tenancy
- **Authentication**: Password hashing via Argon2id / PBKDF2-HMAC-SHA256 (`cryptography`/`hashlib` high iteration count); signed HS256/RS256 JWT access tokens + HttpOnly refresh cookies/session tracking with revocation support (`revoked_tokens` / Redis).
- **10 Enterprise Roles**:
  - `platform_admin`, `org_admin`, `engineering_manager`, `principal_engineer`, `solution_architect`, `senior_developer`, `junior_developer`, `network_engineer`, `ot_engineer`, `auditor`.
- **RBAC Enforcement**: Permission matrix enforced on every REST endpoint and WebSocket handshake (`require_permission(perm, project_id)`), guaranteeing strict cross-organization and cross-project isolation.

## 3. Workspace & Execution Sandbox Isolation
- **No Host Docker Socket in Workspaces**: Neither Python sandboxes nor Ubuntu Linux labs ever mount `/var/run/docker.sock`.
- **Python Sandbox Controls**:
  - Non-root UID `10001` (`nobody`/`sandbox`)
  - `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`
  - Memory limit (`256MB` configurable), CPU quota (`0.5 vCPU`), PID limit (`64`), wall-clock timeout (`30s` default, configurable max)
  - Network policy toggle: `isolated` (`--network=none`) or `project_sim` (private simulation bridge with zero host/internet egress)
  - Path traversal protection (`Path.resolve().is_relative_to(workspace_root)`).
- **Linux Lab Controls**:
  - Real `ubuntu:24.04` container with dedicated project volume, no host filesystem mounts, capability bounding, memory/CPU quotas, lifecycle audit trail.

## 4. OT / Physical Hardware Safety Controls
- **Simulation Default**: All newly created devices default to `source_mode = simulated`.
- **Outbound-Only Edge Agent**: Edge agents initiate outbound TLS/mTLS connections (`edge-agent` -> ForgeOT API) using certificates signed by ForgeOT's internal CA. Zero inbound firewall ports into the OT plant network.
- **Read-Only Default**: Physical hardware devices are read-only by default (`allow_physical_write = False`).
- **Four-Factor Physical Write Gate**:
  1. Device must be `physical_edge` with `allow_physical_write = True` and an active enrolled Edge Agent.
  2. Target register address/function code must exist in `device.write_allowlist` and value must fall within `[min_limit, max_limit]`.
  3. Caller must hold `ot:physical_write` permission (`ot_engineer` / `org_admin` / `engineering_manager` explicit override).
  4. Consequential physical write creates a `WriteApprovalRequest` requiring explicit human approval from a second authorized operator (or authorized OT operator sign-off) before dispatch, logged immutably in `audit_logs`.
- **AI Safety Boundary**: AI Assistant suggestions are strictly advisory; AI cannot invoke physical device writes or execute unapproved production file mutations.
- **Emergency Kill Switch**: One-click `POST /api/v1/edge/{agent_id}/revoke` immediately revokes the agent certificate/token, locks all physical writes (`read_only`), and logs an emergency security event.

## 5. Application Hardening
- Parameterized SQLAlchemy ORM queries (SQL injection prevention)
- Pydantic v2 strict schema validation
- Security headers middleware (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Content-Security-Policy`)
- Redis-backed sliding-window rate limiting on auth, execution, and AI endpoints
- Automatic secret redaction regex filter before logging AI prompts, errors, or audit payloads.
