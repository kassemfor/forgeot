"""Complete SQLAlchemy ORM schema for ForgeOT across all 15 engineering modules."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IdMixin, TimestampMixin, utc_now


# ---------------------------------------------------------------------------
# 1. Identity, Organizations, RBAC & Auditing
# ---------------------------------------------------------------------------
class User(Base, IdMixin, TimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_role: Mapped[str] = mapped_column(String(64), default="senior_developer", nullable=False)


class Organization(Base, IdMixin, TimestampMixin):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    deployment_mode: Mapped[str] = mapped_column(String(64), default="on_premises", nullable=False)
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class OrgMembership(Base, IdMixin, TimestampMixin):
    __tablename__ = "org_memberships"
    __table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_org_user"),)

    org_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(64), default="senior_developer", nullable=False)


class OrgInvitation(Base, IdMixin, TimestampMixin):
    __tablename__ = "org_invitations"

    org_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(64), default="junior_developer", nullable=False)
    invite_token: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    invited_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)


class RevokedToken(Base, IdMixin):
    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AuditLog(Base, IdMixin):
    __tablename__ = "audit_logs"

    org_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    project_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    severity: Mapped[str] = mapped_column(String(32), default="info", nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )


# ---------------------------------------------------------------------------
# 2. Projects, Memberships, Requirements & Documentation
# ---------------------------------------------------------------------------
class Project(Base, IdMixin, TimestampMixin):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("org_id", "slug", name="uq_project_org_slug"),)

    org_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    environment_mode: Mapped[str] = mapped_column(String(32), default="simulation", nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    github_repo: Mapped[str | None] = mapped_column(String(255), nullable=True)
    standards_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class ProjectMembership(Base, IdMixin, TimestampMixin):
    __tablename__ = "project_memberships"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_user"),)

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(64), default="senior_developer", nullable=False)


class Requirement(Base, IdMixin, TimestampMixin):
    __tablename__ = "requirements"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="functional", nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="approved", nullable=False)
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ProjectDocument(Base, IdMixin, TimestampMixin):
    __tablename__ = "project_documents"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(64), default="engineering_spec", nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    author_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)


# ---------------------------------------------------------------------------
# 3. Python Development Studio & Linux Laboratory
# ---------------------------------------------------------------------------
class PythonWorkspace(Base, IdMixin, TimestampMixin):
    __tablename__ = "python_workspaces"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    template: Mapped[str] = mapped_column(String(64), default="modbus_client", nullable=False)
    workspace_path: Mapped[str] = mapped_column(String(512), nullable=False)
    current_branch: Mapped[str] = mapped_column(String(128), default="main", nullable=False)
    network_policy: Mapped[str] = mapped_column(String(32), default="project_sim", nullable=False)
    cpu_limit: Mapped[str] = mapped_column(String(16), default="0.5", nullable=False)
    memory_limit: Mapped[str] = mapped_column(String(16), default="256m", nullable=False)
    timeout_sec: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    packages_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class PythonRunRecord(Base, IdMixin):
    __tablename__ = "python_run_records"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("python_workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    entrypoint: Mapped[str] = mapped_column(String(255), nullable=False)
    run_mode: Mapped[str] = mapped_column(String(32), default="run", nullable=False)
    exit_code: Mapped[int] = mapped_column(Integer, nullable=False)
    stdout: Mapped[str] = mapped_column(Text, default="", nullable=False)
    stderr: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    isolation_mode: Mapped[str] = mapped_column(String(64), default="docker_sandbox", nullable=False)
    executed_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class LinuxWorkspace(Base, IdMixin, TimestampMixin):
    __tablename__ = "linux_workspaces"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    distro: Mapped[str] = mapped_column(String(64), default="ubuntu-24.04", nullable=False)
    container_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    container_name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="stopped", nullable=False)
    cpu_limit: Mapped[str] = mapped_column(String(16), default="1.0", nullable=False)
    memory_limit: Mapped[str] = mapped_column(String(16), default="512m", nullable=False)
    network_mode: Mapped[str] = mapped_column(String(64), default="bridge", nullable=False)
    snapshots_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    active_lab_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


# ---------------------------------------------------------------------------
# 4. Network Engineering Studio
# ---------------------------------------------------------------------------
class NetworkTopology(Base, IdMixin, TimestampMixin):
    __tablename__ = "network_topologies"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    nodes_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    links_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    vlans_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    firewall_rules_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    validation_report_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# ---------------------------------------------------------------------------
# 5. Devices, Modbus & Virtual Factory
# ---------------------------------------------------------------------------
class VirtualFactory(Base, IdMixin, TimestampMixin):
    __tablename__ = "virtual_factories"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(64), default="water_treatment", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="stopped", nullable=False)
    speed_multiplier: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    tick_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    process_state_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    graph_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    active_faults_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class Device(Base, IdMixin, TimestampMixin):
    __tablename__ = "devices"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    factory_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("virtual_factories.id", ondelete="SET NULL"), index=True, nullable=True
    )
    edge_agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("edge_agents.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    device_type: Mapped[str] = mapped_column(String(64), nullable=False)  # plc, rtu, pump, tank, sensor, gateway
    protocol: Mapped[str] = mapped_column(String(32), default="modbus_tcp", nullable=False)  # modbus_tcp, modbus_rtu, mqtt, opcua
    source_mode: Mapped[str] = mapped_column(String(32), default="simulated", nullable=False)  # simulated | physical_edge
    status: Mapped[str] = mapped_column(String(32), default="disconnected", nullable=False)
    host: Mapped[str] = mapped_column(String(128), default="127.0.0.1", nullable=False)
    port: Mapped[int] = mapped_column(Integer, default=15100, nullable=False)
    serial_port: Mapped[str | None] = mapped_column(String(128), nullable=True)
    baud_rate: Mapped[int] = mapped_column(Integer, default=9600, nullable=False)
    data_bits: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    stop_bits: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    parity: Mapped[str] = mapped_column(String(8), default="N", nullable=False)
    unit_id: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    polling_interval_ms: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)
    timeout_ms: Mapped[int] = mapped_column(Integer, default=2000, nullable=False)
    register_map_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    alarm_rules_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    fault_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    # Physical OT Safety Guards
    allow_physical_write: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    write_allowlist_json: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    operating_limits_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class TelemetryPoint(Base, IdMixin):
    __tablename__ = "telemetry_points"
    __table_args__ = (
        Index("ix_telemetry_device_time", "device_id", "recorded_at"),
        Index("ix_telemetry_proj_metric_time", "project_id", "metric_name", "recorded_at"),
    )

    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False
    )
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default="good", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ModbusFrameLog(Base, IdMixin):
    __tablename__ = "modbus_frame_logs"
    __table_args__ = (Index("ix_modbus_device_time", "device_id", "created_at"),)

    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    protocol: Mapped[str] = mapped_column(String(16), nullable=False)  # tcp | rtu
    direction: Mapped[str] = mapped_column(String(8), nullable=False)  # TX | RX
    raw_hex: Mapped[str] = mapped_column(Text, nullable=False)
    decoded_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    crc_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AlarmEvent(Base, IdMixin, TimestampMixin):
    __tablename__ = "alarm_events"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    device_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    severity: Mapped[str] = mapped_column(String(32), default="warning", nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # active, acknowledged, cleared
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class WriteApprovalRequest(Base, IdMixin, TimestampMixin):
    __tablename__ = "write_approval_requests"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    device_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False
    )
    requested_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    function_code: Mapped[int] = mapped_column(Integer, nullable=False)
    register_address: Mapped[int] = mapped_column(Integer, nullable=False)
    target_value: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # pending, approved, rejected, executed


# ---------------------------------------------------------------------------
# 6. Architecture Intelligence, Tasks, Skills Matrix & Traceability
# ---------------------------------------------------------------------------
class ArchitectureDiagram(Base, IdMixin, TimestampMixin):
    __tablename__ = "architecture_diagrams"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    diagram_type: Mapped[str] = mapped_column(String(64), default="c4_container", nullable=False)
    arch_domain: Mapped[str] = mapped_column(String(64), default="software", nullable=False)
    nodes_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    edges_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    dsl_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    mermaid_text: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ArchitectureDecisionRecord(Base, IdMixin, TimestampMixin):
    __tablename__ = "adrs"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    adr_number: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    problem_statement: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_solution: Mapped[str] = mapped_column(Text, nullable=False)
    alternatives: Mapped[str] = mapped_column(Text, default="", nullable=False)
    implications: Mapped[str] = mapped_column(Text, default="", nullable=False)
    security_considerations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    dependencies_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="proposed", nullable=False)
    approver_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    history_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class ArchitectureComponent(Base, IdMixin, TimestampMixin):
    __tablename__ = "arch_components"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("arch_components.id", ondelete="CASCADE"), nullable=True
    )
    hierarchy_level: Mapped[str] = mapped_column(String(32), default="component", nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    business_purpose: Mapped[str] = mapped_column(Text, default="", nullable=False)
    technical_responsibility: Mapped[str] = mapped_column(Text, default="", nullable=False)
    inputs_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    outputs_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    interfaces_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    dependencies_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    data_contracts_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    technology: Mapped[str] = mapped_column(String(128), default="Python 3.13 / FastAPI", nullable=False)
    dev_requirements: Mapped[str] = mapped_column(Text, default="", nullable=False)
    test_requirements: Mapped[str] = mapped_column(Text, default="", nullable=False)
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)


class SkillProfile(Base, IdMixin, TimestampMixin):
    __tablename__ = "skill_profiles"
    __table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_skill_org_user"),)

    org_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Scores 1..5 across the 11 mandatory engineering domains
    skills_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict, nullable=False)
    max_concurrent_tasks: Mapped[int] = mapped_column(Integer, default=5, nullable=False)


class DevTask(Base, IdMixin, TimestampMixin):
    __tablename__ = "dev_tasks"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    component_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("arch_components.id", ondelete="SET NULL"), index=True, nullable=True
    )
    task_code: Mapped[str] = mapped_column(String(64), nullable=False)
    hierarchy_level: Mapped[str] = mapped_column(String(32), default="task", nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    technical_objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    assigned_to: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    required_skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    estimated_hours: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    dependencies_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    test_cases_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    doc_requirements: Mapped[str] = mapped_column(Text, default="", nullable=False)
    repo_reference: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="backlog", nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    github_issue_number: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CodeReview(Base, IdMixin, TimestampMixin):
    __tablename__ = "code_reviews"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dev_tasks.id", ondelete="CASCADE"), index=True, nullable=False
    )
    author_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    reviewer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    branch_name: Mapped[str] = mapped_column(String(128), default="main", nullable=False)
    commit_sha: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    pr_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diff_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    comments_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)  # open, changes_requested, approved


class DefectItem(Base, IdMixin, TimestampMixin):
    __tablename__ = "defects"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("dev_tasks.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reported_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)


class TraceabilityLink(Base, IdMixin, TimestampMixin):
    __tablename__ = "traceability_links"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    relationship: Mapped[str] = mapped_column(String(64), default="implements", nullable=False)


class TestRunRecord(Base, IdMixin):
    __tablename__ = "test_run_records"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    suite_name: Mapped[str] = mapped_column(String(128), nullable=False)
    test_type: Mapped[str] = mapped_column(String(32), default="unit", nullable=False)
    total_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="passed", nullable=False)
    output_log: Mapped[str] = mapped_column(Text, default="", nullable=False)
    component_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


# ---------------------------------------------------------------------------
# 7. GitHub Integration, AI Engineering Assistant & Edge Gateway
# ---------------------------------------------------------------------------
class GitHubIntegrationConfig(Base, IdMixin, TimestampMixin):
    __tablename__ = "github_configs"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    repo_full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_token: Mapped[str] = mapped_column(Text, default="", nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="test_double", nullable=False)  # live_api | test_double
    default_branch: Mapped[str] = mapped_column(String(64), default="main", nullable=False)
    sync_state_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class AIProviderConfig(Base, IdMixin, TimestampMixin):
    __tablename__ = "ai_configs"

    org_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(64), default="local_deterministic", nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), default="forgeot-ot-engineer-v1", nullable=False)
    endpoint_url: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    encrypted_api_key: Mapped[str] = mapped_column(Text, default="", nullable=False)


class AILog(Base, IdMixin):
    __tablename__ = "ai_logs"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    task_kind: Mapped[str] = mapped_column(String(64), default="chat", nullable=False)
    redacted_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    redacted_response: Mapped[str] = mapped_column(Text, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class EdgeAgent(Base, IdMixin, TimestampMixin):
    __tablename__ = "edge_agents"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    site_name: Mapped[str] = mapped_column(String(128), default="OT-DMZ-Site-01", nullable=False)
    enrollment_token_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    agent_secret_hash: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    cert_serial: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cert_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending_enrollment", nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    software_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    config_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    config_signature: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    health_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class EdgeCommand(Base, IdMixin, TimestampMixin):
    __tablename__ = "edge_commands"

    org_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("edge_agents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    command_type: Mapped[str] = mapped_column(String(64), nullable=False)  # modbus_read, modbus_write, rs485_diag, discover
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    signature: Mapped[str] = mapped_column(String(128), nullable=False)
    approval_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)  # queued, dispatched, completed, failed, rejected
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
