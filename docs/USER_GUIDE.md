# ForgeOT User Guide (`docs/USER_GUIDE.md`)

## End-to-End Engineering Workflow
1. **Sign In & Create Project**: Register or log in, create an Organization/Project, and define engineering requirements under **Projects**.
2. **Design OT Network**: Open **Network Engineering Studio**, lay out firewalls, switches, PLCs, RTUs, and workstations, validate IPv4/VLANs, and run TCP probes.
3. **Launch Virtual Factory**: Open **Virtual Factory**, provision *Water Treatment & Pumping Station* (or *Conveyor* / *Thermal Reactor*), click **Start Twin** or **Step 1x**, and observe live WebSocket telemetry.
4. **Test Modbus Communications**: Switch to **Modbus & RS-485 Workbench** to inspect auto-started Modbus TCP & RTU PTY devices, read/write holding/input registers, decode 32-bit floats, and inspect raw hex TX/RX frames.
5. **Develop & Execute Python in Isolated Sandbox**: Open **Python Development Studio**, create a `modbus_client` workspace, select your virtual PLC, and click **Run Script** or **Run Pytest**.
6. **Administer Linux Systems**: Open **Linux Laboratory**, launch an Ubuntu 24.04 container, use the interactive terminal, take snapshots, and complete guided OT/Linux exercises.
7. **Inject & Recover Faults**: In **Virtual Factory**, inject `crc_error`, `timeout`, or `overtemperature`, verify alarms and Modbus error diagnostics, then click **Recover All**.
8. **Architect, Decompose & Assign Work**: Use **Architecture Designer** (C4/UML + ADRs) and **Architecture-to-Dev Engine** to decompose components, generate approved Python scaffolds, auto-generate skill-allocated tasks, review code, and track end-to-end **Traceability**.
9. **Enroll Physical Edge Hardware**: Register an Edge Gateway under **Edge Gateway Management**, deploy `edge-agent/` in the OT DMZ, and manage safe read-only or human-approved write operations under **Device Inventory**.
