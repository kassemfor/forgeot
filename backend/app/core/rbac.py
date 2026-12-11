"""Enterprise Role-Based Access Control (RBAC) definitions across 10 engineering roles."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    PLATFORM_ADMIN = "platform_admin"
    ORG_ADMIN = "org_admin"
    ENGINEERING_MANAGER = "engineering_manager"
    PRINCIPAL_ENGINEER = "principal_engineer"
    SOLUTION_ARCHITECT = "solution_architect"
    SENIOR_DEVELOPER = "senior_developer"
    JUNIOR_DEVELOPER = "junior_developer"
    NETWORK_ENGINEER = "network_engineer"
    OT_ENGINEER = "ot_engineer"
    AUDITOR = "auditor"


class Permission(StrEnum):
    ORG_MANAGE = "org:manage"
    USER_MANAGE = "user:manage"
    PROJECT_CREATE = "project:create"
    PROJECT_READ = "project:read"
    PROJECT_WRITE = "project:write"
    CODE_READ = "code:read"
    CODE_WRITE = "code:write"
    CODE_EXECUTE = "code:execute"
    LINUX_EXEC = "linux:exec"
    LINUX_MANAGE = "linux:manage"
    NETWORK_READ = "network:read"
    NETWORK_WRITE = "network:write"
    MODBUS_READ = "modbus:read"
    MODBUS_SIM_WRITE = "modbus:sim_write"
    FACTORY_OPERATE = "factory:operate"
    ARCH_READ = "arch:read"
    ARCH_WRITE = "arch:write"
    ARCH_APPROVE = "arch:approve"
    TASK_READ = "task:read"
    TASK_ALLOCATE = "task:allocate"
    TASK_WORK = "task:work"
    REVIEW_APPROVE = "review:approve"
    AI_USE = "ai:use"
    EDGE_MANAGE = "edge:manage"
    OT_PHYSICAL_WRITE = "ot:physical_write"
    OT_APPROVE_WRITE = "ot:approve_write"
    AUDIT_READ = "audit:read"


ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.PLATFORM_ADMIN: set(Permission),
    Role.ORG_ADMIN: set(Permission),
    Role.ENGINEERING_MANAGER: {
        Permission.USER_MANAGE,
        Permission.PROJECT_CREATE,
        Permission.PROJECT_READ,
        Permission.PROJECT_WRITE,
        Permission.CODE_READ,
        Permission.CODE_WRITE,
        Permission.CODE_EXECUTE,
        Permission.LINUX_EXEC,
        Permission.LINUX_MANAGE,
        Permission.NETWORK_READ,
        Permission.NETWORK_WRITE,
        Permission.MODBUS_READ,
        Permission.MODBUS_SIM_WRITE,
        Permission.FACTORY_OPERATE,
        Permission.ARCH_READ,
        Permission.ARCH_WRITE,
        Permission.ARCH_APPROVE,
        Permission.TASK_READ,
        Permission.TASK_ALLOCATE,
        Permission.TASK_WORK,
        Permission.REVIEW_APPROVE,
        Permission.AI_USE,
        Permission.EDGE_MANAGE,
        Permission.OT_APPROVE_WRITE,
        Permission.AUDIT_READ,
    },
    Role.PRINCIPAL_ENGINEER: {
        Permission.PROJECT_CREATE,
        Permission.PROJECT_READ,
        Permission.PROJECT_WRITE,
        Permission.CODE_READ,
        Permission.CODE_WRITE,
        Permission.CODE_EXECUTE,
        Permission.LINUX_EXEC,
        Permission.LINUX_MANAGE,
        Permission.NETWORK_READ,
        Permission.NETWORK_WRITE,
        Permission.MODBUS_READ,
        Permission.MODBUS_SIM_WRITE,
        Permission.FACTORY_OPERATE,
        Permission.ARCH_READ,
        Permission.ARCH_WRITE,
        Permission.ARCH_APPROVE,
        Permission.TASK_READ,
        Permission.TASK_ALLOCATE,
        Permission.TASK_WORK,
        Permission.REVIEW_APPROVE,
        Permission.AI_USE,
        Permission.AUDIT_READ,
    },
    Role.SOLUTION_ARCHITECT: {
        Permission.PROJECT_CREATE,
        Permission.PROJECT_READ,
        Permission.PROJECT_WRITE,
        Permission.CODE_READ,
        Permission.NETWORK_READ,
        Permission.NETWORK_WRITE,
        Permission.MODBUS_READ,
        Permission.ARCH_READ,
        Permission.ARCH_WRITE,
        Permission.ARCH_APPROVE,
        Permission.TASK_READ,
        Permission.TASK_ALLOCATE,
        Permission.AI_USE,
    },
    Role.SENIOR_DEVELOPER: {
        Permission.PROJECT_READ,
        Permission.CODE_READ,
        Permission.CODE_WRITE,
        Permission.CODE_EXECUTE,
        Permission.LINUX_EXEC,
        Permission.LINUX_MANAGE,
        Permission.NETWORK_READ,
        Permission.MODBUS_READ,
        Permission.MODBUS_SIM_WRITE,
        Permission.FACTORY_OPERATE,
        Permission.ARCH_READ,
        Permission.TASK_READ,
        Permission.TASK_WORK,
        Permission.REVIEW_APPROVE,
        Permission.AI_USE,
    },
    Role.JUNIOR_DEVELOPER: {
        Permission.PROJECT_READ,
        Permission.CODE_READ,
        Permission.CODE_WRITE,
        Permission.CODE_EXECUTE,
        Permission.LINUX_EXEC,
        Permission.NETWORK_READ,
        Permission.MODBUS_READ,
        Permission.MODBUS_SIM_WRITE,
        Permission.ARCH_READ,
        Permission.TASK_READ,
        Permission.TASK_WORK,
        Permission.AI_USE,
    },
    Role.NETWORK_ENGINEER: {
        Permission.PROJECT_READ,
        Permission.LINUX_EXEC,
        Permission.LINUX_MANAGE,
        Permission.NETWORK_READ,
        Permission.NETWORK_WRITE,
        Permission.MODBUS_READ,
        Permission.FACTORY_OPERATE,
        Permission.ARCH_READ,
        Permission.TASK_READ,
        Permission.TASK_WORK,
        Permission.AI_USE,
        Permission.EDGE_MANAGE,
    },
    Role.OT_ENGINEER: {
        Permission.PROJECT_READ,
        Permission.CODE_READ,
        Permission.CODE_EXECUTE,
        Permission.LINUX_EXEC,
        Permission.NETWORK_READ,
        Permission.MODBUS_READ,
        Permission.MODBUS_SIM_WRITE,
        Permission.FACTORY_OPERATE,
        Permission.ARCH_READ,
        Permission.TASK_READ,
        Permission.TASK_WORK,
        Permission.AI_USE,
        Permission.EDGE_MANAGE,
        Permission.OT_PHYSICAL_WRITE,
        Permission.OT_APPROVE_WRITE,
    },
    Role.AUDITOR: {
        Permission.PROJECT_READ,
        Permission.CODE_READ,
        Permission.NETWORK_READ,
        Permission.MODBUS_READ,
        Permission.ARCH_READ,
        Permission.TASK_READ,
        Permission.AUDIT_READ,
    },
}


def has_permission(role_name: str, permission: Permission, is_platform_admin: bool = False) -> bool:
    """Evaluate if a role grants a given permission."""
    if is_platform_admin:
        return True
    try:
        role = Role(role_name)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(role, set())
