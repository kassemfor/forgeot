# ForgeOT Deployment & Operations Guide (`docs/DEPLOYMENT.md`)

## Supported Deployment Topologies
1. **Local / On-Premises Docker Compose** (`infrastructure/docker/docker-compose.yml`)
2. **Hybrid Cloud Control Plane + OT DMZ Edge Agent** (`edge-agent/Dockerfile` or `edge-agent/forgeot-edge.service`)

## Production Deployment Steps
1. Clone repository onto clean Linux host with Docker & Compose v2 installed.
2. Create `.env` from `.env.example` and replace all secrets (`FORGEOT_JWT_SECRET`, `FORGEOT_ENCRYPTION_KEY`, `FORGEOT_EDGE_SIGNING_SECRET`, `POSTGRES_PASSWORD`, `FORGEOT_BOOTSTRAP_ADMIN_PASSWORD`).
3. Build isolated runtime images:
   ```bash
   docker build -t forgeot-python-sandbox:latest ./execution/python
   docker build -t forgeot-linux-lab:latest ./execution/linux
   ```
4. Start the full stack:
   ```bash
   cd infrastructure/docker
   docker compose --env-file ../../.env up -d --build
   ```
5. Verify health checks:
   - Backend Health: `curl -f http://127.0.0.1:8100/health`
   - Prometheus Metrics: `curl -f http://127.0.0.1:8100/metrics`
   - Frontend UI: `http://127.0.0.1:3000`

## Backup & Restore Procedures
```bash
# Backup PostgreSQL database
./infrastructure/backup/backup.sh ./backups

# Restore from compressed SQL archive
./infrastructure/backup/restore.sh ./backups/forgeot_backup_YYYYMMDDTHHMMSSZ.sql.gz
```

## Upgrade & Rollback
1. Run backup before upgrade (`./infrastructure/backup/backup.sh`).
2. Pull new code/images, run `alembic upgrade head`, and restart services.
3. On regression, roll back database revision (`alembic downgrade -1`) or restore backup archive and redeploy previous container tag.
