# Task SET-001 — System Settings

Implement authorized configuration for hospital profile, departments, staff/doctor references, service catalogue, consultation fees, tax codes, wards, beds, payment methods, invoice numbering and configurable statuses.
Separate configuration APIs from transactional workflows. Validate references and prevent deleting settings already used by clinical/financial records; deactivate instead.
UI: settings navigation by category, list/edit forms, validation, confirmation and audit history.
Acceptance: role-gated CRUD, effective configuration used by downstream modules, no hard-coded business values, tests.
