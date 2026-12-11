# API and Engineering Conventions

## API shape
Prefix: `/api/v1/`.
Use plural resources, consistent pagination, filters, ordering, and validation errors.

Examples:
- `GET /patients/?search=&page=1&page_size=25`
- `POST /patients/`
- `GET /patients/{id}/`
- `GET /reception/queue/?date=&department_id=`
- `POST /opd/encounters/`
- `POST /opd/encounters/{id}/finalize/`
- `POST /invoices/{id}/post/`
- `POST /billing/payments/`
- `POST /ipd/admissions/`
- `POST /ipd/admissions/{id}/transfer/`
- `POST /discharges/{id}/complete/`
- `GET /patients/{id}/timeline/?sections=opd,ipd,billing&page=1`

## Rules
- Use serializers for input/output validation; business rules belong in service/use-case functions, not view methods.
- ViewSets/views stay thin. Use explicit action endpoints for state transitions.
- Never trust totals, role, doctor ID, patient ID, tax rate, or status sent by the browser without server validation.
- Use `transaction.atomic()` for multi-record workflows and `select_for_update()` for scarce resources such as beds and invoice sequences.
- Use idempotency keys for payment provider callbacks and retryable posting operations.
- Return `400` for validation, `401` unauthenticated, `403` forbidden, `404` missing, `409` state/concurrency conflict.
- Use stable UUID public identifiers. Avoid exposing sequential database primary keys as public identifiers.
- Paginate all collection endpoints. Dashboard endpoints return aggregates, not entire records.
- Add filtering/search indexes based on measured query patterns.
- Version clinical notes and posted financial documents; audit who changed what and when.
