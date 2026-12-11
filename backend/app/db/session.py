"""Async database engine, session management, and optional TimescaleDB initialization."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from ..core.config import get_settings
from ..core.logging import logger
from .base import Base

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        kwargs: dict = {"echo": False, "pool_pre_ping": True}
        if settings.database_url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        else:
            kwargs["pool_size"] = 10
            kwargs["max_overflow"] = 20
        _engine = create_async_engine(settings.database_url, **kwargs)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


def reset_db_engine() -> None:
    """Reset cached engine/session factory (used by tests overriding database_url)."""
    global _engine, _session_factory
    _engine = None
    _session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db_schema() -> None:
    """Create tables if needed and activate TimescaleDB hypertable if extension is available."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if engine.dialect.name == "postgresql":
            try:
                res = await conn.execute(
                    text("SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb'")
                )
                if res.scalar_one_or_none():
                    await conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE"))
                    await conn.execute(
                        text(
                            "SELECT create_hypertable('telemetry_points', 'recorded_at', if_not_exists => TRUE, migrate_data => TRUE)"
                        )
                    )
                    logger.info("TimescaleDB hypertable enabled for telemetry_points")
            except Exception as exc:
                logger.info(f"Using standard PostgreSQL indexed time-series table: {exc}")
