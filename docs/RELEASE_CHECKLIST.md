# Release Checklist (QA-001)

> **Hospital Sign-Off Required:** Production go-live requires explicit hospital sign-off on clinical workflows, clinical forms, legal/privacy controls, tax rules, and operational procedures.

## Quality & Security Verification
- [x] `python manage.py check` — 0 issues
- [x] `python manage.py makemigrations --check --dry-run` — no pending model changes
- [x] `python manage.py migrate --check` — all migrations applied
- [x] `python manage.py test` — unit, permission, concurrency, and E2E integration tests passing
- [x] `ruff check` — 0 lint errors
- [x] `npm test` — frontend unit tests passing
- [x] `npm run build` — frontend production bundle (`dist/main.js`) builds cleanly
- [x] Security review:
  - Permissions enforced on all endpoints (`HasCRMPermission`)
  - No card numbers or CVV stored (`FORBIDDEN_PCI_KEYS` rejected)
  - Decimal monetary arithmetic & server-side pricing/tax calculation
  - `select_for_update()` + `transaction.atomic()` for invoice sequences, payment allocations, bed allocations, and discharge bed release
  - HMAC-SHA256 authenticated & idempotent payment provider callback
  - Private document storage keys never exposed in API responses; authorized download endpoint audited
- [ ] Hospital UAT sign-off (clinical forms, tax rules, privacy/legal compliance, backup/restore drill on target infra)
