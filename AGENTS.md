# AGENTS.md — ForgeOT Operating Rules & Memory Protocol

## Project Identity
**ForgeOT** (`Industrial Software, Network & OT Engineering Workbench`) is an integrated enterprise platform unifying Python development, isolated Ubuntu Linux laboratories, TCP/IP & OT network design, Modbus TCP/RTU/RS-485 engineering, a physics-coupled Virtual Industrial Factory, an Architecture-to-Development Intelligence Engine, an AI Engineering Assistant, and a secure outbound-only Edge Agent for physical industrial equipment.

## Operating Rules
1. **Simulation-First, Real-Hardware Capable**: Every industrial workflow runs against real protocol servers (`pymodbus` TCP/RTU) and physics simulations by default; physical writes go exclusively through an enrolled, mTLS-authenticated Edge Agent with default read-only mode, allowlists, operating limits, and human approval.
2. **Zero Fake Integrations**: No mocked Python-to-device execution, no hardcoded command outputs in Linux labs, no hardcoded dashboard values.
3. **Security by Design**: Never mount the host Docker socket into user workspaces. Never expose secrets or GitHub/AI API tokens to the frontend. Enforce organization and project RBAC isolation everywhere.
4. **Memory & Documentation Integrity**: Update `MEMORY.json`, `PROJECT_STATE.md`, `ROADMAP.md`, `DECISIONS.md`, `HANDOFF.md`, `IMPLEMENTATION_STATUS.md`, `KNOWN_ISSUES.md`, and `graphs/*.mmd` after significant milestones.
5. **Honest Verification**: Never claim physical hardware verification without a connected rig; always run unit, integration, security, performance, and Playwright E2E tests and cite actual output.
