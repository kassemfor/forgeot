# ForgeOT Test Strategy (`docs/TEST_STRATEGY.md`)

## Verification Pyramid & Acceptance Gates
1. **Unit Tests (`tests/unit/`)**: Password hashing, Fernet encryption, regex secret redaction, 10-role RBAC matrix, Edge CA/X.509 & HMAC signing, Modbus 0/1-based addressing, CRC-16, INT16/UINT16/INT32/UINT32/FLOAT32 byte/word ordering, CSV import/export, IPv4/VLAN/firewall validation, C4 DSL & Python scaffold generation.
2. **Integration Tests (`tests/integration/`)**: Complete 23-step acceptance scenario executed against real SQLite AND real PostgreSQL 17 databases, genuine PyModbus TCP & RTU (PTY virtual serial) servers, Docker Python sandbox & Ubuntu Linux Lab containers, Dulwich Git, Architecture-to-Dev backlog & traceability, AI Assistant, and Edge Agent enrollment/telemetry cycle.
3. **End-to-End Browser Tests (`tests/e2e/`)**: Playwright Chromium headless execution navigating the live Next.js UI across login, project creation, Virtual Factory provisioning, Modbus execution, Python sandbox runs, Architecture diagrams, AI Assistant, and Edge Gateway registration.
4. **Security Tests (`tests/security/`)**: Cross-tenant isolation (`403`), privilege escalation prevention, session revocation (`401`), workspace path-traversal blocking (`400`), physical device read-only default (`403`), allowlist & operating-limit enforcement, human write approval gating, and Edge Agent emergency revocation.
5. **Performance & Reliability Tests (`tests/performance/`)**: Concurrent Modbus TCP throughput benchmark, database backup (`pg_dump`) & live database restoration verification.
6. **Hardware-in-the-Loop (HIL) Strategy (`docs/HARDWARE_VALIDATION.md`)**: Controlled validation plan for physical PLC/RTU/RS-485 test rigs via Edge Agent.
