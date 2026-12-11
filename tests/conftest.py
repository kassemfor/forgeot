"""Shared pytest fixtures for ForgeOT unit, integration, security, and performance suites."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
EDGE_DIR = Path(__file__).resolve().parents[1] / "edge-agent"
for p in (str(BACKEND_DIR), str(EDGE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Use a clean test database (PostgreSQL if FORGEOT_TEST_PG=1, else isolated per-run SQLite)
TEST_DB_PATH = Path("/tmp/forgeot_test_suite.db")


@pytest_asyncio.fixture(scope="session")
async def test_app():
    if os.environ.get("FORGEOT_TEST_PG") != "1":
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()
        os.environ["FORGEOT_DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH}"
    os.environ.setdefault("FORGEOT_WORKSPACES_ROOT", "/tmp/forgeot_test_workspaces")
    os.environ.setdefault("FORGEOT_CERTS_ROOT", "/tmp/forgeot_test_certs")
    os.environ.setdefault("FORGEOT_RATE_LIMIT_REQUESTS", "10000")

    from app.core.config import get_settings
    from app.db.session import get_engine, get_session_factory, init_db_schema, reset_db_engine
    from app.main import create_app
    from app.services.bootstrap import ensure_bootstrap_data
    from app.services.protocol_engine.service import modbus_runtime
    from app.services.simulation_engine.service import factory_manager

    get_settings.cache_clear()
    reset_db_engine()
    if os.environ.get("FORGEOT_TEST_PG") == "1":
        from app.db.base import Base
        eng = get_engine()
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
    await init_db_schema()
    async with get_session_factory()() as db:
        await ensure_bootstrap_data(db)

    app = create_app()
    yield app

    await factory_manager.stop_all()
    await modbus_runtime.stop_all()
    await get_engine().dispose()


@pytest_asyncio.fixture()
async def client(test_app):
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://testserver") as ac:
        yield ac
