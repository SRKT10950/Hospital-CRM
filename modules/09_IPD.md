# Task IPD-001 — IPD

Implement admission request/confirmation, admission number, bed assignment, bed transfer, stay status, daily charge capture and discharge-ready state.
Use database transaction and row locking for bed allocation. Prevent overlapping active bed assignments and double occupancy. Keep bed state consistent with active assignments.
UI: admission form, bed/ward availability, inpatient census, transfer workflow, stay details and charge review.
Acceptance: concurrency-safe bed allocation, validated transitions, role permissions, audit and tests.
