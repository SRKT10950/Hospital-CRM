# Delivery Roadmap and Dependencies

## Milestone 0 — Product decisions and foundation
Deliverables:
- Confirm hospital workflow, departments, service catalogue, locations, wards/beds, invoice/tax rules, payment modes, numbering, user roles.
- Create Django project, app boundaries, settings split, environment loading, PostgreSQL connection, health endpoint.
- Create standalone LWC OSS application shell, routing, design tokens, global styles, API client, error handling.
- Authentication, user profile, role/permission model, audit event base.
Acceptance: clean setup; migrations run; login/logout; protected API; responsive shell; automated smoke tests.

## Milestone 1 — Patient Master + System Settings
Dependencies: foundation.
- Patient demographics, identifiers, contact and emergency contact, duplicate detection/review.
- Hospital profile, departments, doctors/staff references, services, consultation fees, wards, beds, tax and invoice sequences, payment methods.
Acceptance: patient create/search/update; settings CRUD with permissions; audit trail.

## Milestone 2 — Receptionist Portal + OPD
Dependencies: patient master, settings.
- Reception work queue, patient registration, appointment/visit check-in, token/queue, doctor assignment.
- OPD encounter, vitals reference, diagnosis, notes, follow-up, close encounter.
Acceptance: receptionist creates/checks in patient; doctor sees assigned queue and completes encounter.

## Milestone 3 — Doctor Portal
Dependencies: OPD.
- Assigned patients, visit context, clinical documentation, encounter finalization, follow-up plan.
- Role-limited patient chart access.
Acceptance: doctor can only access authorized patients/encounters; finalized notes are versioned/audited.

## Milestone 4 — Invoice + Billing
Dependencies: settings, OPD.
- Charge catalogue, invoice draft and lines, discounts/adjustments, taxes, posting, receipt, payment allocation, refund/credit note.
- Server-side calculations and immutable posted invoice snapshots.
Acceptance: totals recomputed server-side; posted invoice cannot be silently edited; payment ledger reconciles.

## Milestone 5 — IPD + Discharge
Dependencies: patient master, settings, invoice/billing.
- Admission, bed assignment, transfer, daily charges, IPD stay, clinical events.
- Discharge planning, discharge summary, final bill review, approvals, discharge, bed release.
Acceptance: bed cannot be double-booked; discharge transition is atomic; final charges reconciled.

## Milestone 6 — Patient Record
Dependencies: OPD, IPD, discharge, billing.
- Unified, paginated patient timeline: OPD, IPD, discharge documents, invoices, receipts, attachments.
- Purpose-limited access and access audit for sensitive documents.
Acceptance: chart shows only authorized sections; no giant unbounded API response.

## Milestone 7 — Integration, hardening and release
- End-to-end workflows, permission matrix, accessibility, responsive checks.
- Security review, dependency scan, backup/restore drill, logging/monitoring, performance tests.
- Deployment guide, environment template, migration/rollback plan, user guide.
Acceptance: all quality gates green; restore test completed; release checklist signed off.

## Dependency graph
Foundation → Patient Master → System Settings → Receptionist Portal → OPD → Doctor Portal
System Settings + OPD → Invoice → Billing
Patient Master + System Settings + Billing → IPD → Discharge
OPD + IPD + Discharge + Billing → Patient Record
All modules → Integration and release
