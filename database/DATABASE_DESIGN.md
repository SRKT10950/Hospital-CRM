# Database Design (PostgreSQL)

This is a logical starting schema. Confirm statutory, clinical, and operational requirements before production. Use UUID primary keys, timezone-aware timestamps, explicit foreign keys, indexes, and database constraints.

## Shared conventions
Most business tables:
- `id UUID PRIMARY KEY`
- `created_at`, `updated_at` timestamptz
- `created_by_id`, `updated_by_id` nullable FK to user
- `is_active` where soft deactivation is appropriate
- `version` integer for optimistic concurrency where useful

Do not put a generic `is_deleted` flag on immutable financial/clinical records. Prefer controlled cancellation/void states plus audit history.

## Identity and configuration
- `accounts_user`: username/email, password hash (Django auth), active flag.
- `accounts_role`, `accounts_permission`, `accounts_user_role`, `accounts_role_permission`.
- `core_audit_event`: actor, action, resource_type, resource_id, timestamp, request_id, changed_fields JSONB; avoid copying sensitive clinical text into logs.
- `hospital`: legal/display name, registration/tax identifiers, address, contact.
- `department`: hospital_id, code, name, active.
- `service_catalog`: code, name, category, base_fee, tax_code_id, active.
- `ward`: hospital_id, name, ward_type, active.
- `bed`: ward_id, bed_number, status; unique(ward_id, bed_number).
- `invoice_sequence`: hospital_id, financial_year, prefix, next_number; unique scope.

## Patient master
- `patient`: MRN unique within hospital, legal name, date_of_birth, sex_at_birth if required, preferred name, phone, email, address, blood_group only if clinically justified, active.
- `patient_identifier`: patient_id, identifier_type, identifier_value, issuer; unique(type, value, issuer) as policy allows.
- `patient_contact`: patient_id, contact_type, name, relationship, phone, is_emergency.
- `patient_merge_event`: source_patient_id, target_patient_id, reason, approved_by, merged_at.
Use duplicate detection as a review workflow; do not automatically merge based only on name or phone.

## Reception and OPD
- `appointment`: patient_id, department_id, doctor_id, scheduled_at, status, source, notes.
- `visit`: patient_id, visit_number, visit_date, visit_type, status, check_in_at, department_id, assigned_doctor_id.
- `opd_encounter`: visit_id unique, chief_complaint, clinical_notes, diagnosis_summary, follow_up_at, status, finalized_at.
- `clinical_observation`: encounter_id, code, value, unit, observed_at, recorded_by_id. Define units and permitted ranges.
- `clinical_note_version`: encounter_id, version, content, author_id, created_at, finalized flag.

## IPD and discharge
- `ipd_admission`: patient_id, admission_number, admitted_at, admitting_doctor_id, status, admission_source.
- `bed_assignment`: admission_id, bed_id, start_at, end_at, assigned_by_id. Enforce no overlapping active assignments for a bed (PostgreSQL exclusion constraint or transactional locking).
- `ipd_transfer`: admission_id, from_bed_id, to_bed_id, transferred_at, reason, actor_id.
- `ipd_daily_charge`: admission_id, service_catalog_id, service_date, quantity, unit_price_snapshot, status.
- `discharge`: admission_id unique, planned_at, discharged_at, summary, instructions, status, authorized_by_id.

## Invoices and billing
- `invoice`: patient_id, visit_id nullable, admission_id nullable, invoice_number, status, currency, subtotal, discount_total, tax_total, grand_total, posted_at; unique(hospital_id, invoice_number).
- `invoice_line`: invoice_id, service_catalog_id nullable, description_snapshot, quantity, unit_price, discount_amount, tax_rate_snapshot, line_total.
- `payment`: patient_id, amount, currency, method, external_reference, status, received_at, idempotency_key unique.
- `payment_allocation`: payment_id, invoice_id, amount; prevent over-allocation in service/transaction logic.
- `receipt`: payment_id unique, receipt_number, issued_at.
- `credit_note` / `refund`: link to original invoice/payment, amount, reason, approval, status.

## Patient record and files
- `patient_document`: patient_id, document_type, storage_key, filename, content_type, size, checksum, uploaded_by_id, created_at.
- `patient_record_access`: patient_id, actor_id, purpose, accessed_at, sections_requested.
- Timeline is a read model/query service over source tables; avoid duplicating source-of-truth clinical or finance data.

## Important indexes and constraints
- patient(hospital_id, mrn) unique
- patient(phone), patient(lower(name)) only if search policy requires
- appointment(doctor_id, scheduled_at, status)
- visit(patient_id, visit_date DESC)
- encounter(visit_id) unique
- admission(patient_id, admitted_at DESC)
- bed_assignment(bed_id, start_at, end_at)
- invoice(hospital_id, invoice_number) unique
- payment(idempotency_key) unique
- Foreign keys should generally use `PROTECT` for financial/clinical history.
- Use decimal/numeric for money; never float.
- Store currency and tax snapshots on posted invoices.
