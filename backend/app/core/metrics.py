"""Prometheus instrumentation metrics for ForgeOT."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "forgeot_http_requests_total",
    "Total HTTP requests handled by ForgeOT API",
    ["method", "path", "status"],
)
MODBUS_OPERATIONS_TOTAL = Counter(
    "forgeot_modbus_operations_total",
    "Total Modbus protocol operations executed",
    ["protocol", "operation", "status"],
)
MODBUS_ERRORS_TOTAL = Counter(
    "forgeot_modbus_errors_total",
    "Total Modbus errors (timeouts, CRC failures, exceptions)",
    ["protocol", "error_type"],
)
FACTORY_ACTIVE_SIMULATIONS = Gauge(
    "forgeot_factory_active_simulations",
    "Number of active running virtual factory simulations",
)
SANDBOX_EXECUTION_SECONDS = Histogram(
    "forgeot_sandbox_execution_seconds",
    "Execution duration of isolated Python sandbox runs",
)
EDGE_AGENTS_ONLINE = Gauge(
    "forgeot_edge_agents_online",
    "Number of connected online ForgeOT Edge Agents",
)
TELEMETRY_POINTS_INGESTED = Counter(
    "forgeot_telemetry_points_ingested_total",
    "Total telemetry data points recorded",
    ["source_mode"],
)
