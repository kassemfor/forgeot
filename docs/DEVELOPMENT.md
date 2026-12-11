# ForgeOT Development Guide (`docs/DEVELOPMENT.md`)

## Prerequisites
- Python 3.13+, `uv`, Node.js 22+, Docker Desktop / Docker Engine, PostgreSQL 17 & Redis 7 (via Compose or local)

## Local Development Setup
```bash
# 1. Start PostgreSQL & Redis
cd infrastructure/docker && docker compose up -d postgres redis

# 2. Build execution containers
docker build -t forgeot-python-sandbox:latest ../../execution/python
docker build -t forgeot-linux-lab:latest ../../execution/linux

# 3. Backend virtualenv & migrations
cd ../../backend
uv venv .venv --python 3.13 && source .venv/bin/activate
uv pip install -e ".[dev]" && uv pip install -e "../edge-agent"
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8100 --reload

# 4. Frontend dev server
cd ../frontend
npm install && npm run dev
```

## Running Tests
```bash
# Full backend unit, integration, security & performance suite (SQLite fast mode)
pytest -v tests/unit tests/integration tests/security tests/performance

# Real PostgreSQL 17 mode
FORGEOT_TEST_PG=1 FORGEOT_DATABASE_URL="postgresql+asyncpg://forgeot:forgeot_dev_pw@127.0.0.1:5442/forgeot" pytest -v tests/unit tests/integration tests/security tests/performance

# End-to-End Playwright Chromium suite (against running stack)
FORGEOT_RUN_E2E=1 pytest -v tests/e2e
```
