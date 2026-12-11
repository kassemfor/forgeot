# ForgeOT Administrator Guide (`docs/ADMIN_GUIDE.md`)

## Responsibilities
- **Initial Setup**: Change default bootstrap admin credentials (`admin@forgeot.local`) immediately upon first login.
- **Role-Based Access Control (10 Roles)**: Manage organization memberships and invitations in **Administration**:
  - `platform_admin`, `org_admin`, `engineering_manager`, `principal_engineer`, `solution_architect`, `senior_developer`, `junior_developer`, `network_engineer`, `ot_engineer`, `auditor`.
- **Execution Quotas**: Configure `FORGEOT_EXECUTION_TIMEOUT_SEC`, `FORGEOT_EXECUTION_MEMORY_LIMIT`, and `FORGEOT_EXECUTION_CPU_LIMIT` in `.env`.
- **AI Provider Secrets**: Configure OpenAI, Anthropic, or local Ollama endpoints per organization (API keys encrypted with Fernet at rest).
- **OT Security Governance**: Monitor immutable audit logs (`Administration -> Security & OT Audit Trail`), review pending physical write approvals, and execute immediate Edge Agent revocation when decommissioning or suspecting compromise.
- **Monitoring**: Scrape `GET /metrics` via Prometheus (`http://127.0.0.1:9091`) for HTTP request latency, Modbus error counts, sandbox execution durations, and active factory metrics.
