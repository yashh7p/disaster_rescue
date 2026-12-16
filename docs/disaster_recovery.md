# FloodRescue Operations, Rollback & Disaster Recovery Runbook

## 1. Staging Environment & HTTPS
Run the staging overlay with Caddy TLS termination:
```bash
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d --build
```
`tools/infra/Caddyfile` enforces HTTPS, HSTS, `X-Frame-Options: DENY`, and `X-Content-Type-Options: nosniff`.

## 2. Uptime & Performance Monitoring
- **Liveness / Readiness**: `GET /health` returns DB and Redis/worker status (`status: ok | degraded`).
- **Performance Metrics**: `GET /metrics` exposes `uptime_seconds`, `requests_total`, `errors_4xx`, `errors_5xx`, `avg_latency_ms`, and `p95_latency_ms`.
- **Structured Logs**: Every HTTP request and unhandled exception is emitted as single-line JSON with `request_id` correlation.

## 3. Automated Database Backups
Schedule `tools/scripts/backup_db.sh` via cron (e.g., every 6 hours):
```bash
0 */6 * * * DATABASE_URL=postgresql://floodrescue:...@localhost:5432/floodrescue /opt/floodrescue/tools/scripts/backup_db.sh
```
Default retention is 14 days (`RETENTION_DAYS=14`).

## 4. Disaster Recovery (RPO / RTO)
- **Target RPO**: <= 6 hours (backup cadence); <= 1 minute with PostgreSQL WAL archiving.
- **Target RTO**: <= 15 minutes.
- **Restore Procedure**:
  1. Provision clean Postgres+PostGIS container (`docker compose up -d postgres`).
  2. Restore latest snapshot:
     ```bash
     gunzip -c backups/floodrescue_pg_<timestamp>.sql.gz | psql "$DATABASE_URL"
     ```
  3. Start API, worker, and frontend (`docker compose up -d`).
  4. Verify `GET /health` returns `{"status": "ok"}`.

## 5. Rollback Strategy
1. Tag every production image with the Git SHA (`floodrescue-api:<sha>`).
2. On regression or elevated `errors_5xx` in `/metrics`:
   ```bash
   git checkout <previous-known-good-tag>
   docker compose up -d --build
   ```
3. Database schema changes must remain backward-compatible (additive columns/indexes) so rollbacks never require destructive down-migrations.
