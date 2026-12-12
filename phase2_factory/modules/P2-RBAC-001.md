# P2-RBAC-001 — Backend authorization hardening
Dependencies: P2-USR-001, P2-DOC-001, P2-VIT-001, P2-INV-001, P2-PDF-001

## Implementation
Inventory every API and file endpoint. Default deny, enforce role/action and object scope (hospital, department, doctor, patient as applicable). Protect list/retrieve/create/update/deactivate/sign/finalize/issue/refund/download/export. Prevent IDOR and privilege escalation; filter querysets and validate related objects. UI visibility is not authorization. Complete matrix and negative API tests.

## Acceptance gate
- Demonstrate each requirement with code references and test evidence.
- Run relevant backend tests and frontend build (audit records baseline only).
- Document changed files, migrations, permission checks, failures and rollback.
- Save evidence using quality/EVIDENCE.md; do not mark done with unresolved failures.
