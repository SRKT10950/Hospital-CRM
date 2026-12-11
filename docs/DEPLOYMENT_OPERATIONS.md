# Deployment and Operations Guide

> **Production Readiness Notice:** Do not declare production readiness until the hospital validates all clinical workflows, clinical forms, legal/privacy compliance requirements, local tax rules, and operational controls.

## 1. Environment Variables
Configure the following variables in `.env` (never commit `.env` or secrets to source control):
- `SECRET_KEY`: Cryptographically random Django secret key (required in production).
- `DEBUG`: Must be `false` in production.
- `ALLOWED_HOSTS`: Comma-separated hostnames (e.g., `crm.hospital.example`).
- `DATABASE_URL`: PostgreSQL connection string (`postgresql://user:pass@host:5432/healthcare_crm`).
- `CORS_ALLOWED_ORIGINS` & `CSRF_TRUSTED_ORIGINS`: Comma-separated origin URLs for the frontend SPA.
- `PAYMENT_WEBHOOK_SECRET`: Shared HMAC-SHA256 secret used to authenticate `POST /api/v1/billing/payments/callback/` (`X-Webhook-Signature`).
- `PRIVATE_STORAGE_ROOT`: Directory outside any web-served static root for `PatientDocument` uploads (defaults to `<repo>/private_storage`).
- `TIME_ZONE`: Hospital local timezone (default `Asia/Kolkata`).

## 2. Static Assets & Frontend Build
1. Build frontend bundle:
   ```bash
   cd frontend
   npm ci
   npm run build
   ```
   Serve `frontend/dist/` via Nginx/CDN or reverse proxy; proxy `/api/` to the Django ASGI/WSGI upstream.
2. Collect Django static assets:
   ```bash
   cd backend
   python manage.py collectstatic --noinput
   ```

## 3. Database Migrations
Always verify migration state before starting application workers:
```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py migrate --check
```

## 4. Health Checks
- Endpoint: `GET /api/v1/health/`
- Returns `200 OK` with API version and database connectivity status. Configure load balancer / container readiness probes against this endpoint.

## 5. Backup and Restore
- **Database backup**:
  ```bash
  pg_dump --format=custom --no-owner --file="backup_$(date +%Y%m%d_%H%M%S).dump" "$DATABASE_URL"
  ```
- **Private document storage backup**: Archive `PRIVATE_STORAGE_ROOT` alongside the database snapshot so `PatientDocument.storage_key` references stay consistent.
- **Restore & Verification**:
  1. Restore database into a staging instance:
     ```bash
     pg_restore --clean --if-exists --no-owner --dbname="$STAGING_DATABASE_URL" backup_file.dump
     ```
  2. Restore `PRIVATE_STORAGE_ROOT` directory.
  3. Run `python manage.py migrate --check` and verify `GET /api/v1/health/`, patient counts, posted invoice totals, and sample document downloads.

## 6. Logs and Audit Trail
- Every API request carries a `request_id` via `RequestIdMiddleware` (`apps.core.middleware`).
- Sensitive reads (patient chart timeline, document downloads, encounter/invoice/payment views) and state transitions (posting, voiding, refunds, bed transfers, discharge completion) are recorded in `core_audit_event` (`AuditEvent`).

## 7. Upgrade and Rollback
1. Take a fresh PostgreSQL + `PRIVATE_STORAGE_ROOT` backup.
2. Deploy new backend & frontend artifacts.
3. Run `python manage.py migrate`.
4. Verify `GET /api/v1/health/` and smoke-test login + core workflows.
5. **Rollback**: Stop new workers, restore previous application artifacts, and if schema changed, roll back migrations (`python manage.py migrate <app> <previous_migration>`) or restore from the pre-upgrade snapshot.

## 8. Incident Response
1. **Triage**: Check `/api/v1/health/`, application logs by `request_id`, and `AuditEvent` records.
2. **Containment**: Revoke compromised user sessions/accounts, rotate `SECRET_KEY` or `PAYMENT_WEBHOOK_SECRET` if exposed, and block offending IPs at the reverse proxy.
3. **Recovery & Postmortem**: Restore from verified backup if data integrity was impacted, document root cause, and add regression tests before re-enabling traffic.
