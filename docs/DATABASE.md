# ForgeOT Database Architecture (`docs/DATABASE.md`)

## 1. Engine & Migration Strategy
- **Primary RDBMS**: PostgreSQL 17 (`asyncpg` + SQLAlchemy 2.1 async ORM).
- **Migrations**: Managed via `alembic` under `backend/alembic/`.
- **Time-Series Telemetry**: `telemetry_points` uses composite `(device_id, recorded_at DESC)` and `(project_id, metric_name, recorded_at DESC)` B-tree/BRIN indexes; initialization automatically creates a TimescaleDB hypertable if the `timescaledb` extension is present, degrading gracefully to standard partitioned/indexed PostgreSQL on vanilla `postgres:17-alpine`.
- **Secrets Storage**: GitHub PATs, AI provider API keys, and Edge signing keys are encrypted at rest with Fernet (`cryptography`) derived from `FORGEOT_ENCRYPTION_KEY`.

## 2. Core Entity-Relationship Overview
```mermaid
erDiagram
  ORGANIZATIONS ||--o{ ORG_MEMBERSHIPS : has
  USERS ||--o{ ORG_MEMBERSHIPS : belongs
  ORGANIZATIONS ||--o{ PROJECTS : owns
  PROJECTS ||--o{ PROJECT_MEMBERSHIPS : scopes
  PROJECTS ||--o{ REQUIREMENTS : tracks
  PROJECTS ||--o{ ARCHITECTURE_DIAGRAMS : models
  PROJECTS ||--o{ ADRS : records
  PROJECTS ||--o{ ARCH_COMPONENTS : decomposes
  ARCH_COMPONENTS ||--o{ TASKS : generates
  USERS ||--o{ SKILL_PROFILES : defines
  TASKS ||--o{ CODE_REVIEWS : validates
  PROJECTS ||--o{ NETWORK_TOPOLOGIES : designs
  PROJECTS ||--o{ DEVICES : inventories
  DEVICES ||--o{ TELEMETRY_POINTS : emits
  DEVICES ||--o{ MODBUS_FRAMES : logs
  DEVICES ||--o{ ALARMS : raises
  PROJECTS ||--o{ EDGE_AGENTS : enrolls
  EDGE_AGENTS ||--o{ EDGE_COMMANDS : executes
  PROJECTS ||--o{ WORKSPACES : runs
  PROJECTS ||--o{ TEST_RUNS : records
  ORGANIZATIONS ||--o{ AUDIT_LOGS : audits
```

## 3. Key Tables & Isolation Invariants
- Every project-scoped table carries `org_id` and `project_id` with foreign keys `ON DELETE CASCADE`.
- **Tenancy Invariant**: API authorization verifies `(user_id, org_id)` membership and project-level role permissions before any SQL fetch.
- **Physical vs. Simulated Telemetry Invariant**: `devices.source_mode` (`simulated` vs `physical_edge`) and `telemetry_points.is_simulated` boolean explicitly separate digital twin data from real Edge hardware measurements.
- **Traceability Invariant**: `traceability_links` connects `source_type`/`source_id` -> `target_type`/`target_id` across all 8 lifecycle stages (`requirement`, `adr`, `component`, `task`, `commit`, `pull_request`, `test_run`, `deployment`).
