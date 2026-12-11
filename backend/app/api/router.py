"""Aggregate FastAPI router for all ForgeOT modules."""

from __future__ import annotations

from fastapi import APIRouter

from . import (
    ai,
    architecture,
    auth,
    command_center,
    devices,
    edge,
    factory,
    github,
    linux_lab,
    modbus,
    network,
    projects,
    python_studio,
    tasks,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(command_center.router)
api_router.include_router(projects.router)
api_router.include_router(python_studio.router)
api_router.include_router(linux_lab.router)
api_router.include_router(network.router)
api_router.include_router(modbus.router)
api_router.include_router(factory.router)
api_router.include_router(devices.router)
api_router.include_router(architecture.router)
api_router.include_router(tasks.router)
api_router.include_router(github.router)
api_router.include_router(ai.router)
api_router.include_router(edge.router)
