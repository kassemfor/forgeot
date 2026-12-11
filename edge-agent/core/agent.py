"""ForgeOT Edge Agent Core Runtime (Outbound-only authenticated OT gateway)."""

from __future__ import annotations

import asyncio
import json
import os
import platform
import time
from pathlib import Path
from typing import Any

import httpx

from adapters.modbus_adapter import (
    execute_modbus_read,
    execute_modbus_write_guarded,
    list_serial_interfaces,
)
from security.crypto import save_mtls_bundle, verify_hmac_signature
from storage.buffer import LocalTelemetryBuffer


class ForgeOTEdgeAgent:
    def __init__(
        self,
        *,
        server_url: str,
        agent_id: str,
        signing_secret: str = "forgeot-dev-edge-hmac-signing-secret",
        state_dir: str = "/tmp/forgeot_edge_state",
        software_version: str = "1.0.0",
    ) -> None:
        self.server_url = server_url.rstrip("/")
        self.agent_id = agent_id
        self.signing_secret = signing_secret
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.software_version = software_version
        self.buffer = LocalTelemetryBuffer(str(self.state_dir / "buffer.db"))
        self.credentials_path = self.state_dir / "credentials.json"
        self.config: dict[str, Any] = {"read_only_mode": True, "polling_interval_ms": 1000, "device_allowlist": []}
        self.creds: dict[str, str] = {}
        if self.credentials_path.exists():
            self.creds = json.loads(self.credentials_path.read_text(encoding="utf-8"))

    async def enroll(self, enrollment_token: str, transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any]:
        async with httpx.AsyncClient(base_url=self.server_url, transport=transport, timeout=10.0) as client:
            r = await client.post(
                "/api/v1/edge-agent/enroll",
                json={
                    "agent_id": self.agent_id,
                    "enrollment_token": enrollment_token,
                    "software_version": self.software_version,
                },
            )
            r.raise_for_status()
            data = r.json()

        paths = save_mtls_bundle(
            str(self.state_dir / "certs"),
            data["ca_cert_pem"],
            data["certificate_pem"],
            data["private_key_pem"],
        )
        self.creds = {
            "agent_secret": data["agent_secret"],
            "cert_fingerprint": data["cert_fingerprint"],
            **paths,
        }
        self.credentials_path.write_text(json.dumps(self.creds), encoding="utf-8")
        if verify_hmac_signature(data["config"], data["config_signature"], self.signing_secret):
            self.config = data["config"]
        self.buffer.log_audit("enrolled", {"cert_fingerprint": data["cert_fingerprint"]})
        return data

    def _auth_headers(self) -> dict[str, str]:
        return {
            "X-Edge-Secret": self.creds.get("agent_secret", ""),
            "X-Cert-Fingerprint": self.creds.get("cert_fingerprint", ""),
        }

    async def run_once(self, transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any]:
        """Execute one outbound heartbeat + telemetry flush + signed command poll cycle."""
        async with httpx.AsyncClient(base_url=self.server_url, transport=transport, timeout=10.0) as client:
            hb = await client.post(
                f"/api/v1/edge-agent/{self.agent_id}/heartbeat",
                headers=self._auth_headers(),
                json={
                    "software_version": self.software_version,
                    "health": {
                        "hostname": platform.node(),
                        "arch": platform.machine(),
                        "serial_ports": list_serial_interfaces(),
                        "timestamp": time.time(),
                    },
                },
            )
            hb.raise_for_status()
            hb_data = hb.json()
            if verify_hmac_signature(hb_data["config"], hb_data["config_signature"], self.signing_secret):
                self.config = hb_data["config"]

            # Flush locally buffered telemetry
            batch = self.buffer.pop_batch(100)
            flushed = 0
            if batch:
                resp = await client.post(
                    f"/api/v1/edge-agent/{self.agent_id}/telemetry",
                    headers=self._auth_headers(),
                    json={"points": [item[1] for item in batch]},
                )
                if resp.status_code == 200:
                    self.buffer.delete_ids([item[0] for item in batch])
                    flushed = resp.json().get("accepted", 0)

            # Poll queued outbound commands
            cmd_resp = await client.get(
                f"/api/v1/edge-agent/{self.agent_id}/commands/poll",
                headers=self._auth_headers(),
            )
            cmds = cmd_resp.json() if cmd_resp.status_code == 200 else []
            executed = 0
            for cmd in cmds:
                cmd_type = cmd["command_type"]
                payload = cmd["payload"]
                if cmd_type == "rs485_diag":
                    res = {"ports": list_serial_interfaces()}
                    ok = True
                elif cmd_type == "modbus_read":
                    res = await execute_modbus_read(
                        protocol=payload.get("protocol", "modbus_tcp"),
                        host=payload.get("host", "127.0.0.1"),
                        port=int(payload.get("port", 502)),
                        serial_port=payload.get("serial_port"),
                        unit_id=int(payload.get("unit_id", 1)),
                        register_type=payload.get("register_type", "holding_register"),
                        address=int(payload.get("address", 0)),
                        count=int(payload.get("count", 4)),
                    )
                    ok = bool(res.get("ok"))
                elif cmd_type == "modbus_write":
                    if not cmd.get("approval_id"):
                        res = {"ok": False, "error": "MISSING_OPERATOR_APPROVAL_ID"}
                        ok = False
                    else:
                        res = await execute_modbus_write_guarded(
                            read_only_mode=bool(self.config.get("read_only_mode", True)),
                            allowlist=list(self.config.get("device_allowlist", [])),
                            protocol=payload.get("protocol", "modbus_tcp"),
                            host=payload.get("host", "127.0.0.1"),
                            port=int(payload.get("port", 502)),
                            serial_port=payload.get("serial_port"),
                            baud_rate=int(payload.get("baud_rate", 9600)),
                            unit_id=int(payload.get("unit_id", 1)),
                            register_type=payload.get("register_type", "holding_register"),
                            address=int(payload.get("address", 0)),
                            value=payload.get("value", 0),
                        )
                        ok = bool(res.get("ok"))
                else:
                    res = {"info": f"Handled command {cmd_type}"}
                    ok = True

                self.buffer.log_audit(f"command:{cmd_type}", res)
                await client.post(
                    f"/api/v1/edge-agent/{self.agent_id}/commands/{cmd['id']}/result",
                    headers=self._auth_headers(),
                    json={"status": "completed" if ok else "failed", "result": res},
                )
                executed += 1

            return {"heartbeat": "ok", "flushed_points": flushed, "commands_executed": executed}


async def main() -> None:
    server_url = os.environ["FORGEOT_SERVER_URL"]
    agent_id = os.environ["FORGEOT_AGENT_ID"]
    enroll_token = os.environ.get("FORGEOT_ENROLLMENT_TOKEN", "")
    signing_secret = os.environ.get("FORGEOT_EDGE_SIGNING_SECRET", "forgeot-dev-edge-hmac-signing-secret")
    agent = ForgeOTEdgeAgent(server_url=server_url, agent_id=agent_id, signing_secret=signing_secret)
    if enroll_token and not agent.creds.get("agent_secret"):
        await agent.enroll(enroll_token)
    while True:
        try:
            await agent.run_once()
        except Exception as exc:
            agent.buffer.log_audit("cycle_error", {"error": str(exc)})
        await asyncio.sleep(max(1.0, agent.config.get("polling_interval_ms", 1000) / 1000.0))


if __name__ == "__main__":
    asyncio.run(main())
