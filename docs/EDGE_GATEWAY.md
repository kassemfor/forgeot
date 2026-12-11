# ForgeOT Edge Gateway & Hybrid Hardware Guide (`docs/EDGE_GATEWAY.md`)

## Architecture & Security Model
```mermaid
flowchart LR
  OT["Physical PLC / RTU / RS-485"] <-->|"Local Subnet / Serial Only"| Edge["ForgeOT Edge Agent (DMZ / IPC)"]
  Edge -->|"Outbound Only mTLS + Signed Config + SQLite Offline Buffer"| CP["ForgeOT Control Plane"]
```

- **Zero Inbound OT Exposure**: Customer firewalls do not open any inbound ports into the plant OT zone. The Edge Agent initiates all connections outbound.
- **Mutual TLS & Identity**: Upon enrollment (`/api/v1/edge-agent/enroll`), ForgeOT's internal Root CA issues a unique X.509 client certificate + private key + fingerprint binding.
- **Offline Buffering**: Local SQLite queue (`edge-agent/storage/buffer.py`) buffers telemetry during WAN disconnects and flushes chronologically on recovery.
- **Signed Configs & Read-Only Default**: Every config bundle is HMAC-SHA256 signed (`verify_hmac_signature`). Physical devices default to `read_only_mode=True`; writes require explicit device authorization, register allowlist membership, operating limit bounds, and human operator approval (`WriteApprovalRequest`).
- **Emergency Revocation**: Revoking an agent immediately rejects future heartbeats/telemetry/polls and locks all bound physical devices.

## Installation on Industrial Linux Host
```bash
cd edge-agent
python3 -m venv .venv && source .venv/bin/activate
pip install .
# Configure /etc/forgeot-edge/agent.env with FORGEOT_SERVER_URL, FORGEOT_AGENT_ID, FORGEOT_ENROLLMENT_TOKEN
sudo cp forgeot-edge.service /etc/systemd/system/
sudo systemctl enable --now forgeot-edge
```
