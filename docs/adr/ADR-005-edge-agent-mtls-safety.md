# ADR-005: Outbound-Only mTLS Edge Agent with Read-Only Default OT Safety

- **Status:** Accepted
- **Date:** 2026-12-11
- **Context:** Physical industrial devices inside customer OT networks must never be exposed directly to the internet or uncontrolled cloud writes.
- **Decision:** Implement `edge-agent/` as an autonomous Linux service making outbound mTLS-authenticated connections to ForgeOT, storing offline telemetry in a local SQLite buffer, verifying HMAC-signed configuration bundles, defaulting all physical devices to read-only, and enforcing a four-factor human-approved write gate with register allowlists and safety clamp limits.
- **Consequences:** Aligns with IEC 62443 DMZ segmentation and prevents unapproved physical actuation.
