# Software Factory Operating Rules

You are the lead architect and implementation agent. Build a functioning application, not a slide deck or static prototype.

## Required loop for every task
1. Inspect the existing repository before changing files. Preserve working code and conventions.
2. Write a short implementation plan and list touched files.
3. Implement backend model, migration, service, serializer, API, permissions and tests where applicable.
4. Implement LWC OSS UI using shared components and the API client.
5. Run formatting/lint, Django system checks, migrations check, backend tests, frontend build and frontend tests.
6. Fix all failures caused by your changes. Do not suppress tests or weaken assertions to get green.
7. Update docs and task evidence.
8. Do not mark complete while acceptance criteria are unmet.

## Architecture rules
- Standalone LWC OSS only; no Salesforce platform APIs, Apex, Lightning Data Service, or Salesforce authentication.
- Django REST Framework is the only business API.
- PostgreSQL is the source of truth.
- Keep clinical, billing and identity domains separated.
- Use service-layer functions for business transactions.
- Server-side permissions on every read and write endpoint; object-level checks where needed.
- Avoid N+1 queries and unbounded collections.
- No dummy data or fake API responses.
- No hardcoded secrets, hostnames, ports, credentials, or production URLs.
- Use environment variables and provide `.env.example` with safe placeholders.
- Add audit events for sensitive access and important state transitions.
- Use decimal arithmetic for money.
- State transitions must be explicit and validated.
- Use timezone-aware datetimes.
- Ensure accessible labels, keyboard navigation, loading, empty, error and success states.

## Definition of Done
- All task acceptance criteria pass.
- Migrations are committed and reversible where feasible.
- Tests cover success, validation failure, unauthorized access and important edge cases.
- Frontend build succeeds.
- API contract and module docs are updated.
- No placeholder buttons, TODO-only flows, dummy data or fake success messages remain.
