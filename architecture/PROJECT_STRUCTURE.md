# Recommended Repository Structure

```text
healthcare-crm/
  backend/
    manage.py
    config/
      settings/          # base.py, development.py, production.py, test.py
      urls.py
      asgi.py
      wsgi.py
    apps/
      accounts/
      core/              # base models, audit, health, common permissions
      patients/
      settings_catalog/
      reception/
      opd/
      doctor_portal/
      billing/
      invoices/
      ipd/
      discharge/
      patient_records/
    requirements/
    tests/
  frontend/
    src/
      modules/
        app/
        shared/
        patientMaster/
        systemSettings/
        receptionistPortal/
        opd/
        doctorPortal/
        invoice/
        billing/
        ipd/
        discharge/
        patientRecord/
      styles/
      services/          # API client, auth, error mapping
      router/
    rollup.config.js     # or Vite config if LWC OSS compatibility is verified
    package.json
  factory/
  docs/
  scripts/
  .env.example
  README.md
```

## Django app responsibilities
- `core`: timestamps, UUID/base model, audit event, API exception conventions.
- `accounts`: users, roles, permissions, login/session or JWT.
- `patients`: patient master and identifiers.
- `settings_catalog`: hospital configuration and reference catalogues.
- `reception`: appointments, check-in, queues.
- `opd`: outpatient encounters and clinical workflow.
- `doctor_portal`: doctor-facing query/use-case layer; do not duplicate clinical data models.
- `invoices`: invoice header, lines, tax/discount snapshots, numbering.
- `billing`: payments, allocations, refunds, receipts and reconciliation.
- `ipd`: admission, stay, bed allocation, transfer, daily charges.
- `discharge`: discharge workflow and summary.
- `patient_records`: chart/timeline read models and document access.

## Frontend principles
Use reusable LWC components: data-table, search-box, form-field, modal, toast, pagination, status-pill, patient-banner, loading-state, empty-state, confirmation-dialog. Module pages compose shared components; do not duplicate them.
