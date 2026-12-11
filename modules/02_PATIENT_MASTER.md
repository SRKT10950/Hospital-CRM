# Task PAT-001 — Patient Master

Implement patient registration and master data.
Fields: hospital scope, MRN, legal/preferred name, DOB, contact details, address, identifiers, emergency contacts, active status. Only collect sensitive demographic/clinical fields when the hospital confirms a valid need.
Features: create, search, view, update, deactivate, duplicate candidate review, merge workflow with approval and immutable merge audit.
API: paginated search with MRN/name/phone filters; detail endpoint returns only master data.
UI: patient search, registration form, patient detail/edit, duplicate review. Validate phone/email/date and duplicate policy.
Acceptance: permissions, uniqueness, duplicate review, audit, pagination and tests.
