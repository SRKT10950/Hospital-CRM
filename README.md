# Healthcare CRM Software Factory
**Django REST Framework + standalone LWC OSS + PostgreSQL**

This package is a software-factory blueprint for building a working hospital CRM in controlled, testable increments. Scope:
- OPD
- IPD
- Discharge
- Invoice
- Billing and payments
- Doctor Portal
- Receptionist Portal
- Patient Record
- Patient Master
- System Settings

## Important: what this ZIP does
It contains the project roadmap, architecture, database design, CSS foundation, module-specific build scripts/prompts, acceptance tests, and a Python factory runner that queues the work in dependency order.

The factory runner does **not** independently generate application source code. It prepares one precise task at a time for a coding agent (Antigravity, Codex, or another agent), records progress, and enforces a test/acceptance gate before allowing the next task. A coding agent must execute the task against the project repository.

## Factory workflow
1. Extract this ZIP into the project root (or copy its contents into a new repository).
2. Read `factory/FACTORY_RULES.md`.
3. Run `python factory/factory.py status`.
4. Run `python factory/factory.py next` to print the next ready-to-execute task.
5. Give the printed task to your coding agent with the repository opened.
6. Agent implements the task, runs the required checks, and updates the task status:
   `python factory/factory.py done <TASK-ID> --evidence "tests and files created"`
7. If a task fails, use:
   `python factory/factory.py block <TASK-ID> --reason "..."`.
8. Continue until `python factory/factory.py status` reports all tasks complete.

Windows:
`py -3 factory\factory.py status`

## Build constraints
- No dummy/demo patient records, seeded invoices, fake appointments, or placeholder users.
- No Salesforce dependency. LWC OSS runs standalone.
- Backend is authoritative for permissions, validation, totals, and workflow transitions.
- Use PostgreSQL in production. SQLite may be used only for fast local tests if explicitly approved.
- Avoid over-fetching: use pagination, filters, summary endpoints, and select_related/prefetch_related.
- Each module owns its models/services/serializers/views/urls/tests where practical.
- Business-critical operations use database transactions and audit events.
- Never expose secrets in source control. Use environment variables.
- Do not mark a task complete unless tests pass and acceptance criteria are met.

## Suggested local development
Backend: Python virtual environment + Django + DRF + PostgreSQL.
Frontend: Node.js + LWC OSS + Rollup/Vite build tooling.
Docker is optional for local development; it is not required by this blueprint.
