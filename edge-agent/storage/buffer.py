"""Offline SQLite telemetry & audit buffer for resilient WAN-disconnected OT operation."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class LocalTelemetryBuffer:
    def __init__(self, db_path: str = "/tmp/forgeot_edge_buffer.db") -> None:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_buffer (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                value REAL NOT NULL,
                unit TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS edge_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    def push_telemetry(self, device_id: str, metric_name: str, value: float, unit: str = "") -> None:
        self.conn.execute(
            "INSERT INTO telemetry_buffer (device_id, metric_name, value, unit, recorded_at) VALUES (?, ?, ?, ?, ?)",
            (device_id, metric_name, float(value), unit, datetime.now(UTC).isoformat()),
        )
        self.conn.commit()

    def pop_batch(self, limit: int = 100) -> list[tuple[int, dict[str, Any]]]:
        rows = self.conn.execute(
            "SELECT id, device_id, metric_name, value, unit, recorded_at FROM telemetry_buffer ORDER BY id ASC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            (
                r[0],
                {
                    "device_id": r[1],
                    "metric_name": r[2],
                    "value": r[3],
                    "unit": r[4],
                    "recorded_at": r[5],
                },
            )
            for r in rows
        ]

    def delete_ids(self, ids: list[int]) -> None:
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        self.conn.execute(f"DELETE FROM telemetry_buffer WHERE id IN ({placeholders})", ids)
        self.conn.commit()

    def log_audit(self, event: str, details: dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT INTO edge_audit (event, details, created_at) VALUES (?, ?, ?)",
            (event, json.dumps(details), datetime.now(UTC).isoformat()),
        )
        self.conn.commit()
