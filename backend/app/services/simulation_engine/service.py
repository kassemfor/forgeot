"""Module 6 / Recommendation 1: Complete Virtual Industrial Factory Digital Twin & Process Physics Engine."""

from __future__ import annotations

import asyncio
import copy
import math
from typing import Any

from fastapi import WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.metrics import FACTORY_ACTIVE_SIMULATIONS, TELEMETRY_POINTS_INGESTED
from ...db.models import AlarmEvent, Device, TelemetryPoint, VirtualFactory
from ...db.session import get_session_factory
from ..protocol_engine.service import modbus_runtime, protocol_to_reference_address

SCENARIO_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "water_treatment": {
        "name": "Water Treatment & Pumping Station",
        "description": "Intake storage tank TK-101, Booster Pump P-101, Control Valve V-101, Flow Meter FT-101, Level Sensor LT-101, Pressure PT-101, PLC-WT-01 (Modbus TCP) & RTU Gateway GW-WT-01 (Modbus RTU).",
        "initial_state": {
            "tank_level_pct": 52.0,
            "inflow_m3h": 18.0,
            "outflow_m3h": 16.5,
            "pump_running": True,
            "pump_speed_pct": 75.0,
            "valve_position_pct": 80.0,
            "discharge_pressure_bar": 4.1,
            "water_temp_c": 21.4,
            "motor_temp_c": 46.0,
            "motor_current_a": 14.2,
            "power_kw": 8.4,
        },
        "graph": {
            "nodes": [
                {"id": "tk101", "type": "tank", "label": "Intake Tank TK-101", "x": 80, "y": 140},
                {"id": "lt101", "type": "level_sensor", "label": "Level Sensor LT-101", "x": 80, "y": 30},
                {"id": "p101", "type": "pump", "label": "Booster Pump P-101", "x": 310, "y": 140},
                {"id": "v101", "type": "valve", "label": "Control Valve V-101", "x": 520, "y": 140},
                {"id": "ft101", "type": "flow_meter", "label": "Flow Meter FT-101", "x": 720, "y": 140},
                {"id": "pt101", "type": "pressure_sensor", "label": "Pressure PT-101", "x": 520, "y": 30},
                {"id": "plc01", "type": "plc", "label": "PLC-WT-01 (Modbus TCP)", "x": 310, "y": 290},
                {"id": "gw01", "type": "gateway", "label": "RTU Gateway GW-WT-01", "x": 560, "y": 290},
                {"id": "hmi01", "type": "hmi", "label": "SCADA HMI Panel", "x": 80, "y": 290},
            ],
            "edges": [
                {"id": "e1", "source": "tk101", "target": "p101", "label": "Suction"},
                {"id": "e2", "source": "p101", "target": "v101", "label": "Discharge"},
                {"id": "e3", "source": "v101", "target": "ft101", "label": "Header"},
                {"id": "e4", "source": "lt101", "target": "plc01", "label": "4-20mA"},
                {"id": "e5", "source": "pt101", "target": "gw01", "label": "RS-485"},
                {"id": "e6", "source": "plc01", "target": "p101", "label": "VFD Cmd"},
                {"id": "e7", "source": "hmi01", "target": "plc01", "label": "Modbus TCP"},
            ],
        },
        "devices": [
            {
                "name": "PLC-WT-01 (Water Main Controller)",
                "device_type": "plc",
                "protocol": "modbus_tcp",
                "unit_id": 1,
                "register_map": [
                    {"name": "pump_start_cmd", "register_type": "coil", "protocol_address": 0, "data_type": "bool", "unit": "bool", "writable": True},
                    {"name": "alarm_active", "register_type": "discrete_input", "protocol_address": 0, "data_type": "bool", "unit": "bool", "writable": False},
                    {"name": "pump_speed_setpoint", "register_type": "holding_register", "protocol_address": 0, "data_type": "uint16", "scale": 0.1, "unit": "%", "writable": True},
                    {"name": "valve_setpoint", "register_type": "holding_register", "protocol_address": 1, "data_type": "uint16", "scale": 0.1, "unit": "%", "writable": True},
                    {"name": "tank_level_pct", "register_type": "input_register", "protocol_address": 0, "data_type": "uint16", "scale": 0.1, "unit": "%", "writable": False},
                    {"name": "flow_m3h", "register_type": "input_register", "protocol_address": 1, "data_type": "uint16", "scale": 0.1, "unit": "m3/h", "writable": False},
                    {"name": "pressure_bar", "register_type": "input_register", "protocol_address": 2, "data_type": "uint16", "scale": 0.01, "unit": "bar", "writable": False},
                    {"name": "motor_temp_c", "register_type": "input_register", "protocol_address": 3, "data_type": "uint16", "scale": 0.1, "unit": "C", "writable": False},
                ],
            },
            {
                "name": "GW-WT-01 (RS-485 Sensor RTU)",
                "device_type": "rtu",
                "protocol": "modbus_rtu",
                "unit_id": 2,
                "register_map": [
                    {"name": "water_temp_c", "register_type": "holding_register", "protocol_address": 0, "data_type": "uint16", "scale": 0.1, "unit": "C", "writable": False},
                    {"name": "motor_current_a", "register_type": "holding_register", "protocol_address": 1, "data_type": "uint16", "scale": 0.1, "unit": "A", "writable": False},
                    {"name": "power_kw", "register_type": "holding_register", "protocol_address": 2, "data_type": "uint16", "scale": 0.1, "unit": "kW", "writable": False},
                ],
            },
        ],
    },
    "conveyor_production": {
        "name": "Industrial Production & Conveyor System",
        "description": "Main Conveyor CB-201, Drive Motor M-201, VFD-201, Part Counter CT-201, Bearing Temp TT-201, Power Meter PM-201, PLC-CONV-01.",
        "initial_state": {
            "conveyor_running": True,
            "line_speed_mpm": 24.0,
            "motor_rpm": 1440.0,
            "motor_load_pct": 62.0,
            "bearing_temp_c": 48.5,
            "parts_produced": 120.0,
            "power_kw": 11.2,
            "jam_detected": False,
        },
        "graph": {
            "nodes": [
                {"id": "cb201", "type": "conveyor", "label": "Conveyor Belt CB-201", "x": 120, "y": 120},
                {"id": "m201", "type": "motor", "label": "Drive Motor M-201", "x": 360, "y": 120},
                {"id": "tt201", "type": "temperature_sensor", "label": "Bearing Temp TT-201", "x": 360, "y": 30},
                {"id": "ct201", "type": "sensor", "label": "Part Counter CT-201", "x": 580, "y": 120},
                {"id": "pm201", "type": "power_meter", "label": "Power Meter PM-201", "x": 580, "y": 240},
                {"id": "plc201", "type": "plc", "label": "PLC-CONV-01", "x": 200, "y": 250},
            ],
            "edges": [
                {"id": "c1", "source": "m201", "target": "cb201", "label": "Shaft Drive"},
                {"id": "c2", "source": "cb201", "target": "ct201", "label": "Part Flow"},
                {"id": "c3", "source": "plc201", "target": "m201", "label": "Modbus TCP"},
                {"id": "c4", "source": "tt201", "target": "plc201", "label": "RTD"},
            ],
        },
        "devices": [
            {
                "name": "PLC-CONV-01 (Line Controller)",
                "device_type": "plc",
                "protocol": "modbus_tcp",
                "unit_id": 1,
                "register_map": [
                    {"name": "conveyor_enable", "register_type": "coil", "protocol_address": 0, "data_type": "bool", "unit": "bool", "writable": True},
                    {"name": "speed_setpoint_mpm", "register_type": "holding_register", "protocol_address": 0, "data_type": "uint16", "scale": 0.1, "unit": "m/min", "writable": True},
                    {"name": "motor_rpm", "register_type": "input_register", "protocol_address": 0, "data_type": "uint16", "scale": 1.0, "unit": "RPM", "writable": False},
                    {"name": "bearing_temp_c", "register_type": "input_register", "protocol_address": 1, "data_type": "uint16", "scale": 0.1, "unit": "C", "writable": False},
                    {"name": "parts_produced", "register_type": "input_register", "protocol_address": 2, "data_type": "uint16", "scale": 1.0, "unit": "pcs", "writable": False},
                    {"name": "power_kw", "register_type": "input_register", "protocol_address": 3, "data_type": "uint16", "scale": 0.1, "unit": "kW", "writable": False},
                ],
            }
        ],
    },
    "thermal_tank_flow": {
        "name": "Thermal Reactor, Tank, Pressure & Flow Facility",
        "description": "Pressurized Vessel TK-301, Electric Heater HT-301, Cooling Jacket Valve CV-301, Circulation Pump P-301, Temp TT-301, Pressure PT-301, Flow FT-301, PLC-THM-01.",
        "initial_state": {
            "reactor_temp_c": 68.0,
            "target_temp_c": 72.0,
            "heater_power_pct": 55.0,
            "cooling_valve_pct": 20.0,
            "vessel_pressure_bar": 2.35,
            "circulation_flow_lpm": 48.0,
            "tank_level_pct": 68.0,
            "heater_enabled": True,
        },
        "graph": {
            "nodes": [
                {"id": "tk301", "type": "tank", "label": "Reactor Vessel TK-301", "x": 300, "y": 110},
                {"id": "ht301", "type": "heater", "label": "Heater HT-301", "x": 110, "y": 110},
                {"id": "cv301", "type": "cooler", "label": "Cooling Valve CV-301", "x": 500, "y": 110},
                {"id": "tt301", "type": "temperature_sensor", "label": "Temp TT-301", "x": 300, "y": 20},
                {"id": "pt301", "type": "pressure_sensor", "label": "Pressure PT-301", "x": 450, "y": 20},
                {"id": "plc301", "type": "plc", "label": "PLC-THM-01", "x": 300, "y": 250},
            ],
            "edges": [
                {"id": "t1", "source": "ht301", "target": "tk301", "label": "Thermal Energy"},
                {"id": "t2", "source": "cv301", "target": "tk301", "label": "Coolant Loop"},
                {"id": "t3", "source": "plc301", "target": "ht301", "label": "PID Output"},
                {"id": "t4", "source": "tt301", "target": "plc301", "label": "Feedback"},
            ],
        },
        "devices": [
            {
                "name": "PLC-THM-01 (Thermal & Pressure Controller)",
                "device_type": "plc",
                "protocol": "modbus_tcp",
                "unit_id": 1,
                "register_map": [
                    {"name": "heater_enable", "register_type": "coil", "protocol_address": 0, "data_type": "bool", "unit": "bool", "writable": True},
                    {"name": "target_temp_c", "register_type": "holding_register", "protocol_address": 0, "data_type": "uint16", "scale": 0.1, "unit": "C", "writable": True},
                    {"name": "cooling_valve_pct", "register_type": "holding_register", "protocol_address": 1, "data_type": "uint16", "scale": 0.1, "unit": "%", "writable": True},
                    {"name": "reactor_temp_c", "register_type": "input_register", "protocol_address": 0, "data_type": "uint16", "scale": 0.1, "unit": "C", "writable": False},
                    {"name": "vessel_pressure_bar", "register_type": "input_register", "protocol_address": 1, "data_type": "uint16", "scale": 0.01, "unit": "bar", "writable": False},
                    {"name": "circulation_flow_lpm", "register_type": "input_register", "protocol_address": 2, "data_type": "uint16", "scale": 0.1, "unit": "L/min", "writable": False},
                ],
            }
        ],
    },
}


class FactorySimulationManager:
    """Manages active background Virtual Factory physics tasks & WebSocket subscribers."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._ws_clients: dict[str, set[WebSocket]] = {}

    def register_ws(self, project_id: str, ws: WebSocket) -> None:
        self._ws_clients.setdefault(project_id, set()).add(ws)

    def unregister_ws(self, project_id: str, ws: WebSocket) -> None:
        clients = self._ws_clients.get(project_id)
        if clients:
            clients.discard(ws)

    async def broadcast(self, project_id: str, payload: dict[str, Any]) -> None:
        clients = list(self._ws_clients.get(project_id, set()))
        for ws in clients:
            try:
                await ws.send_json(payload)
            except Exception:
                self.unregister_ws(project_id, ws)

    def is_running(self, factory_id: str) -> bool:
        t = self._tasks.get(factory_id)
        return t is not None and not t.done()

    async def start_factory(self, factory_id: str) -> None:
        if self.is_running(factory_id):
            return
        self._tasks[factory_id] = asyncio.create_task(self._run_loop(factory_id))
        FACTORY_ACTIVE_SIMULATIONS.set(sum(1 for t in self._tasks.values() if not t.done()))

    async def stop_factory(self, factory_id: str) -> None:
        t = self._tasks.pop(factory_id, None)
        if t and not t.done():
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
        FACTORY_ACTIVE_SIMULATIONS.set(sum(1 for task in self._tasks.values() if not task.done()))

    async def stop_all(self) -> None:
        for fid in list(self._tasks.keys()):
            await self.stop_factory(fid)

    async def step_once(self, factory_id: str) -> dict[str, Any]:
        """Advance factory physics by exactly one deterministic step and sync devices + telemetry."""
        session_factory = get_session_factory()
        async with session_factory() as db:
            res = await db.execute(select(VirtualFactory).where(VirtualFactory.id == factory_id))
            factory = res.scalar_one_or_none()
            if factory is None:
                return {}
            d_res = await db.execute(select(Device).where(Device.factory_id == factory_id))
            devices = list(d_res.scalars().all())

            # Ensure all simulated devices attached to this factory are actively serving Modbus
            for dev in devices:
                if dev.source_mode == "simulated" and dev.status != "faulted":
                    if modbus_runtime.get(dev.id) is None:
                        managed = await modbus_runtime.start_server(
                            device_id=dev.id,
                            protocol=dev.protocol,
                            host=dev.host,
                            port=dev.port,
                            unit_id=dev.unit_id,
                            baud_rate=dev.baud_rate,
                            parity=dev.parity,
                            stop_bits=dev.stop_bits,
                        )
                        dev.port = managed.port
                        if managed.serial_pair:
                            dev.serial_port = managed.serial_pair.client_port
                        dev.status = "simulated_running"

            state = dict(factory.process_state_json)
            faults = [f.get("type") for f in factory.active_faults_json if f.get("active", True)]
            dt = max(0.25, min(factory.speed_multiplier, 10.0))

            # Sync commands written externally via Modbus into simulation state
            await self._pull_modbus_commands(devices, factory.scenario_type, state)

            # Advance realistic coupled physics
            new_alarms: list[tuple[str, str, str, str | None]] = []
            primary_dev_id = devices[0].id if devices else None

            if factory.scenario_type == "water_treatment":
                pump_on = bool(state.get("pump_running", True)) and "pump_failure" not in faults
                if "pump_failure" in faults:
                    state["pump_running"] = False
                    new_alarms.append(("critical", "PUMP_TRIP", "Booster Pump P-101 tripped due to mechanical failure", primary_dev_id))

                speed = float(state.get("pump_speed_pct", 75.0)) if pump_on else 0.0
                valve = float(state.get("valve_position_pct", 80.0))
                level = float(state.get("tank_level_pct", 52.0))

                # Dry-run interlock if tank drops below 8%
                if level < 8.0 and pump_on:
                    pump_on = False
                    speed = 0.0
                    state["pump_running"] = False
                    new_alarms.append(("critical", "LOW_LEVEL_INTERLOCK", "Tank TK-101 < 8%: Pump dry-run interlock engaged", primary_dev_id))

                inflow = 18.0 + 1.5 * math.sin(factory.tick_count * 0.15)
                outflow = (speed / 100.0) * (valve / 100.0) * 26.0 if pump_on else 0.0
                level = max(0.0, min(100.0, level + (inflow - outflow) * 0.08 * dt))

                pressure = round((speed / 100.0) * 6.2 * (1.15 - 0.3 * (valve / 100.0)), 2) if pump_on else 0.25
                if "pressure_alarm" in faults:
                    pressure = 8.9
                    new_alarms.append(("critical", "HIGH_PRESSURE", "Discharge pressure PT-101 exceeded 8.0 bar limit", primary_dev_id))

                m_temp = float(state.get("motor_temp_c", 46.0))
                target_temp = 54.0 + (speed / 100.0) * 14.0 if pump_on else 24.0
                if "overtemperature" in faults:
                    target_temp = 102.0
                m_temp += (target_temp - m_temp) * 0.12 * dt
                if m_temp > 85.0:
                    new_alarms.append(("critical", "MOTOR_OVERTEMP", f"Motor winding temperature critical: {m_temp:.1f} C", primary_dev_id))

                if "sensor_failure" in faults:
                    outflow = -99.9
                    new_alarms.append(("warning", "SENSOR_FAULT", "Flow sensor FT-101 out-of-range signal", primary_dev_id))

                state.update(
                    {
                        "inflow_m3h": round(inflow, 2),
                        "outflow_m3h": round(outflow, 2),
                        "tank_level_pct": round(level, 2),
                        "discharge_pressure_bar": round(pressure, 2),
                        "motor_temp_c": round(m_temp, 2),
                        "motor_current_a": round((speed / 100.0) * 18.5 if pump_on else 0.4, 2),
                        "power_kw": round((speed / 100.0) * 11.4 if pump_on else 0.2, 2),
                        "water_temp_c": round(21.2 + 0.3 * math.sin(factory.tick_count * 0.05), 2),
                    }
                )

            elif factory.scenario_type == "conveyor_production":
                running = bool(state.get("conveyor_running", True)) and "pump_failure" not in faults
                speed = float(state.get("line_speed_mpm", 24.0)) if running else 0.0
                rpm = speed * 60.0
                b_temp = float(state.get("bearing_temp_c", 48.0))
                target_b = (52.0 + speed * 0.6) if running else 25.0
                if "overtemperature" in faults:
                    target_b = 98.0
                b_temp += (target_b - b_temp) * 0.12 * dt
                if b_temp > 80.0:
                    new_alarms.append(("critical", "BEARING_OVERTEMP", f"Drive bearing temp critical: {b_temp:.1f} C", primary_dev_id))
                parts = float(state.get("parts_produced", 120.0)) + ((speed / 12.0) * dt if running else 0.0)
                state.update(
                    {
                        "motor_rpm": round(rpm, 1),
                        "bearing_temp_c": round(b_temp, 2),
                        "parts_produced": round(parts, 0),
                        "motor_load_pct": round(30.0 + speed * 1.4 if running else 0.0, 1),
                        "power_kw": round(1.2 + speed * 0.42 if running else 0.1, 2),
                    }
                )

            else:  # thermal_tank_flow
                heater_on = bool(state.get("heater_enabled", True))
                temp = float(state.get("reactor_temp_c", 68.0))
                target = float(state.get("target_temp_c", 72.0))
                cool_valve = float(state.get("cooling_valve_pct", 20.0))
                err = target - temp
                heat_pct = max(0.0, min(100.0, 40.0 + err * 8.0)) if heater_on else 0.0
                if "overtemperature" in faults:
                    heat_pct = 100.0
                    cool_valve = 0.0
                d_temp = ((heat_pct * 0.06) - (cool_valve * 0.04) - 0.02 * (temp - 22.0)) * dt
                temp = max(15.0, min(160.0, temp + d_temp))
                pressure = round(1.01 + max(0.0, (temp - 25.0) * 0.032), 2)
                if "pressure_alarm" in faults or pressure > 4.5:
                    if "pressure_alarm" in faults:
                        pressure = 5.4
                    new_alarms.append(("critical", "VESSEL_OVERPRESSURE", f"Vessel PT-301 at {pressure:.2f} bar", primary_dev_id))
                if temp > 95.0:
                    new_alarms.append(("critical", "REACTOR_OVERTEMP", f"Reactor TT-301 at {temp:.1f} C", primary_dev_id))
                state.update(
                    {
                        "reactor_temp_c": round(temp, 2),
                        "heater_power_pct": round(heat_pct, 1),
                        "vessel_pressure_bar": pressure,
                        "circulation_flow_lpm": round(45.0 + 3.0 * math.sin(factory.tick_count * 0.2), 2),
                    }
                )

            factory.tick_count += 1
            factory.process_state_json = state

            # Push physics state back into Modbus SimDevice registers
            await self._push_modbus_registers(devices, factory.scenario_type, state, bool(new_alarms))

            # Persist time-series telemetry & active alarms
            for metric_name, val in state.items():
                if isinstance(val, (int, float)) and not isinstance(val, bool) and primary_dev_id:
                    db.add(
                        TelemetryPoint(
                            org_id=factory.org_id,
                            project_id=factory.project_id,
                            device_id=primary_dev_id,
                            metric_name=metric_name,
                            value=float(val),
                            unit="",
                            is_simulated=True,
                        )
                    )
                    TELEMETRY_POINTS_INGESTED.labels(source_mode="simulated").inc()

            for sev, code, msg, did in new_alarms:
                existing_alarm = (
                    await db.execute(
                        select(AlarmEvent).where(
                            AlarmEvent.project_id == factory.project_id,
                            AlarmEvent.code == code,
                            AlarmEvent.status == "active",
                        )
                    )
                ).scalar_one_or_none()
                if existing_alarm is None:
                    db.add(
                        AlarmEvent(
                            org_id=factory.org_id,
                            project_id=factory.project_id,
                            device_id=did,
                            severity=sev,
                            code=code,
                            message=msg,
                            status="active",
                            is_simulated=True,
                        )
                    )

            await db.commit()

            snapshot = {
                "factory_id": factory.id,
                "project_id": factory.project_id,
                "scenario_type": factory.scenario_type,
                "status": factory.status,
                "tick_count": factory.tick_count,
                "process_state": state,
                "active_faults": factory.active_faults_json,
                "alarms": [{"severity": s, "code": c, "message": m} for s, c, m, _ in new_alarms],
            }
            await self.broadcast(factory.project_id, snapshot)
            return snapshot

    async def _pull_modbus_commands(
        self, devices: list[Device], scenario_type: str, state: dict[str, Any]
    ) -> None:
        if not devices:
            return
        srv = modbus_runtime.get(devices[0].id)
        if srv is None:
            return
        if scenario_type == "water_treatment":
            state["pump_running"] = bool(srv.coils[0])
            if srv.holding_registers[0] > 0:
                state["pump_speed_pct"] = min(100.0, srv.holding_registers[0] / 10.0)
            if srv.holding_registers[1] > 0:
                state["valve_position_pct"] = min(100.0, srv.holding_registers[1] / 10.0)
        elif scenario_type == "conveyor_production":
            state["conveyor_running"] = bool(srv.coils[0])
            if srv.holding_registers[0] > 0:
                state["line_speed_mpm"] = min(80.0, srv.holding_registers[0] / 10.0)
        elif scenario_type == "thermal_tank_flow":
            state["heater_enabled"] = bool(srv.coils[0])
            if srv.holding_registers[0] > 0:
                state["target_temp_c"] = min(150.0, srv.holding_registers[0] / 10.0)
            if srv.holding_registers[1] > 0:
                state["cooling_valve_pct"] = min(100.0, srv.holding_registers[1] / 10.0)

    async def _push_modbus_registers(
        self, devices: list[Device], scenario_type: str, state: dict[str, Any], has_alarm: bool
    ) -> None:
        if not devices:
            return
        d0 = devices[0]
        if scenario_type == "water_treatment":
            await modbus_runtime.sync_registers(
                d0.id,
                coils={0: bool(state.get("pump_running", True))},
                discrete_inputs={0: has_alarm},
                holding_registers={
                    0: int(round(state.get("pump_speed_pct", 75.0) * 10)),
                    1: int(round(state.get("valve_position_pct", 80.0) * 10)),
                },
                input_registers={
                    0: int(round(state.get("tank_level_pct", 0.0) * 10)),
                    1: max(0, int(round(state.get("outflow_m3h", 0.0) * 10))),
                    2: int(round(state.get("discharge_pressure_bar", 0.0) * 100)),
                    3: int(round(state.get("motor_temp_c", 0.0) * 10)),
                },
            )
            if len(devices) > 1:
                await modbus_runtime.sync_registers(
                    devices[1].id,
                    holding_registers={
                        0: int(round(state.get("water_temp_c", 20.0) * 10)),
                        1: int(round(state.get("motor_current_a", 0.0) * 10)),
                        2: int(round(state.get("power_kw", 0.0) * 10)),
                    },
                )
        elif scenario_type == "conveyor_production":
            await modbus_runtime.sync_registers(
                d0.id,
                coils={0: bool(state.get("conveyor_running", True))},
                holding_registers={0: int(round(state.get("line_speed_mpm", 24.0) * 10))},
                input_registers={
                    0: int(round(state.get("motor_rpm", 0.0))),
                    1: int(round(state.get("bearing_temp_c", 0.0) * 10)),
                    2: int(round(state.get("parts_produced", 0.0))),
                    3: int(round(state.get("power_kw", 0.0) * 10)),
                },
            )
        else:
            await modbus_runtime.sync_registers(
                d0.id,
                coils={0: bool(state.get("heater_enabled", True))},
                holding_registers={
                    0: int(round(state.get("target_temp_c", 72.0) * 10)),
                    1: int(round(state.get("cooling_valve_pct", 20.0) * 10)),
                },
                input_registers={
                    0: int(round(state.get("reactor_temp_c", 0.0) * 10)),
                    1: int(round(state.get("vessel_pressure_bar", 0.0) * 100)),
                    2: int(round(state.get("circulation_flow_lpm", 0.0) * 10)),
                },
            )

    async def _run_loop(self, factory_id: str) -> None:
        while True:
            try:
                await self.step_once(factory_id)
                await asyncio.sleep(1.0)
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(1.5)


async def provision_factory_scenario(
    db: AsyncSession,
    *,
    org_id: str,
    project_id: str,
    scenario_type: str,
    custom_name: str | None = None,
) -> tuple[VirtualFactory, list[Device]]:
    """Create a complete operational Virtual Factory and its backing simulated PLC/RTU Modbus servers."""
    bp = SCENARIO_BLUEPRINTS.get(scenario_type)
    if bp is None:
        bp = SCENARIO_BLUEPRINTS["water_treatment"]
        scenario_type = "water_treatment"

    factory = VirtualFactory(
        org_id=org_id,
        project_id=project_id,
        name=custom_name or bp["name"],
        scenario_type=scenario_type,
        status="stopped",
        speed_multiplier=1.0,
        process_state_json=copy.deepcopy(bp["initial_state"]),
        graph_json=copy.deepcopy(bp["graph"]),
        active_faults_json=[],
    )
    db.add(factory)
    await db.flush()

    created_devices: list[Device] = []
    for dspec in bp["devices"]:
        reg_map = []
        for r in dspec["register_map"]:
            reg_map.append(
                {
                    **r,
                    "reference_address": protocol_to_reference_address(r["register_type"], r["protocol_address"]),
                }
            )
        port = modbus_runtime.allocate_port()
        dev = Device(
            org_id=org_id,
            project_id=project_id,
            factory_id=factory.id,
            name=dspec["name"],
            device_type=dspec["device_type"],
            protocol=dspec["protocol"],
            source_mode="simulated",
            status="disconnected",
            host="127.0.0.1",
            port=port,
            unit_id=dspec["unit_id"],
            register_map_json=reg_map,
            alarm_rules_json=[],
            fault_config_json={},
            allow_physical_write=False,
        )
        db.add(dev)
        await db.flush()
        # Start genuine PyModbus server immediately & seed initial coils/holding registers
        init_co = [False] * 64
        init_hr = [0] * 128
        if scenario_type == "water_treatment" and dspec["protocol"] == "modbus_tcp":
            init_co[0] = True
            init_hr[0] = 750
            init_hr[1] = 800
        elif scenario_type == "conveyor_production":
            init_co[0] = True
            init_hr[0] = 240
        elif scenario_type == "thermal_tank_flow":
            init_co[0] = True
            init_hr[0] = 720
            init_hr[1] = 200

        managed = await modbus_runtime.start_server(
            device_id=dev.id,
            protocol=dev.protocol,
            host=dev.host,
            port=dev.port,
            unit_id=dev.unit_id,
            initial_co=init_co,
            initial_hr=init_hr,
        )
        dev.port = managed.port
        if managed.serial_pair:
            dev.serial_port = managed.serial_pair.client_port
        dev.status = "simulated_running"
        created_devices.append(dev)

    return factory, created_devices


factory_manager = FactorySimulationManager()
