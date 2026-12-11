# ForgeOT Project Memory Overview

ForgeOT integrates software engineering, Linux systems administration, OT networking, industrial protocol simulation, physics-based digital twins, software architecture decomposition, developer management, AI assistance, and secure physical edge gateways in one cohesive platform.

## Cross-Module Data Spine
1. **Organization -> Project**: All assets are isolated by `org_id` and `project_id`.
2. **Project -> Requirements -> ADRs -> Architecture Components -> Tasks -> Code/PRs -> Tests -> Deployment**: Full bidirectional traceability.
3. **Project -> Network Nodes/Links -> Virtual Factory Devices -> Modbus Register Maps -> Telemetry -> Alarms**: Live shared topology & protocol execution.
4. **Project -> Workspaces (Python / Linux) -> Git Repo -> Sandbox Execution**: Python code developed in the studio runs in isolated containers and talks directly over real Modbus TCP/RTU to the project's Virtual Factory.
5. **Project -> Edge Agents -> Hardware Adapters -> Write Approvals**: Outbound-authenticated physical device integration behind strict human approval gates.
