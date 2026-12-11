# Task OPD-001 — OPD

Implement outpatient visit and encounter workflow: visit creation from check-in, doctor assignment, chief complaint, clinical notes, diagnosis summary, observations/vitals reference, follow-up plan, finalize/close.
Clinical note edits after finalization must create an amendment/version with author and timestamp; never silently overwrite finalized documentation.
UI: OPD queue, encounter workspace, patient context, notes, observations, follow-up and finalize confirmation.
Acceptance: transaction-safe encounter lifecycle, role/object permissions, note versioning, pagination, tests.
