# ForgeOT Security Testing Report (`docs/SECURITY_TESTING.md`)

**Execution Timestamp**: 2026-12-11T19:23:27Z  
**Result**: **3 / 3 Automated Security Suites PASSED** (plus static & container hardening verification)

| Test ID | Security Control Tested | Preconditions | Execution Procedure | Expected Result | Actual Result | Status | Defects |
|---|---|---|---|---|---|---|---|
| **SEC-01** | Multi-Tenant Organization & Project Isolation | Two distinct organizations (`Alpha Secure Org`, `Beta Rival Org`) | Org A creates a project; Org B attempts `GET /api/v1/projects/{proj_a_id}` | `403 Forbidden` cross-tenant denial | Returned `403` | **PASS** | None |
| **SEC-02** | Self-Registration Privilege Escalation Prevention | Unauthenticated caller | `POST /api/v1/auth/register` requesting `role: "platform_admin"` | Role downgraded; `is_platform_admin` forced `False` | `is_platform_admin == False` | **PASS** | None |
| **SEC-03** | JWT Session Revocation on Logout | Valid logged-in bearer token | Call `POST /api/v1/auth/logout`, then reuse token on `GET /api/v1/auth/me` | `401 Unauthorized` revoked session | Returned `401` | **PASS** | None |
| **SEC-04** | Workspace Path Traversal Protection | Authenticated Python Studio workspace | Request `GET /api/v1/python-workspaces/{id}/file?path=../../../../etc/passwd` | `400 Bad Request` path escapes workspace root | Returned `400` | **PASS** | None |
| **SEC-05** | Physical OT Read-Only Default, Allowlist & Operating Limit Gates | Enrolled Edge Agent + physical device (`write_allowlist=[10]`, `limits=[0..100]`) | Attempt write before authorization (`403`), write to non-allowlisted addr `99` (`403`), write out-of-range `999` (`400`), valid write (`pending_human_approval`) | Fail-closed at every gate; valid write queued for human approval | All 4 safety gate assertions passed | **PASS** | None |
| **SEC-06** | Edge Agent Emergency Revocation | Active enrolled Edge Agent | `POST /api/v1/edge-agents/{id}/revoke` | Agent marked `revoked`, bound devices locked | Status `revoked` | **PASS** | None |
| **SEC-07** | Sliding-Window Rate Limiter (`429`) | `RateLimiter` instance | Issue 4 calls on limit `3/60s`; verify HTTP `429` | 4th call raises `429 Too Many Requests` | Raised `429` cleanly | **PASS** | Fixed middleware `JSONResponse(429)` conversion |
| **SEC-08** | Container Sandbox Non-Root & Socket Isolation | `forgeot-python-sandbox` & `forgeot-linux-lab` | Inspect container execution flags (`--user 10001:10001 --cap-drop=ALL --security-opt=no-new-privileges:true`, no host `/var/run/docker.sock` inside workspaces) | Workspaces cannot access host Docker daemon or escalate privileges | Confirmed by inspection & live run | **PASS** | None |
| **SEC-09** | Security Response Headers & Secret Redaction | Live FastAPI HTTP server | Inspect HTTP headers on `/health` and AI redacted log output | `nosniff`, `DENY`, `no-store` headers present; `sk-` secrets redacted | All headers verified on `HTTP 200` | **PASS** | None |
