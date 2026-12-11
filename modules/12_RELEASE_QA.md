# Task QA-001 — Integration, Security and Release

Complete end-to-end workflows from `quality/DEFINITION_OF_DONE.md`. Add integration tests across reception→OPD→invoice→payment and admission→IPD→charges→discharge.
Review permissions, object-level access, CSRF/CORS, authentication, secrets, upload validation, audit logs, query performance, pagination and concurrency.
Add deployment and operations documentation: environment variables, static assets, migrations, backup/restore, health checks, logs, upgrade/rollback and incident response.
Do not claim production readiness until the hospital validates workflows, clinical forms, legal/privacy requirements, tax rules and operational controls.
Acceptance: all tests/builds green; backup restore evidence documented; release checklist completed.
