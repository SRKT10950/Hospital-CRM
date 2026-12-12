# Task evidence — P2-AUD-001 (Existing Implementation Audit)

**Task ID / Date:** `P2-AUD-001` / `2026-12-11`  
**Scope:** Read-only baseline audit of repository, models, migrations, APIs, LWC OSS components, permissions, and deployment prior to Phase 2 implementation. No application code was modified.

---

## 1. Feature Classification & Code Evidence

| Phase 2 Feature | Status | Code Evidence & Findings |
|---|---|---|
| **P2-UX-001 — Modern responsive UI/UX** | **Partial** | Design tokens exist in [tokens.css](file:///d:/Hospital%20CRM/frontend/styles/tokens.css#L1-L25) and shared components exist (`layoutShell`, `modal`, `patientBanner`, `patientPicker`, `toastContainer`, `statusPill`, `loadingState`, `emptyState`). However, newer modules (`invoicePage.css`, `billingPage.css`, `ipdPage.css`, `dischargePage.css`, `patientRecordPage.css`) hardcode hex colors instead of `var(--color-*)` tokens, and `invoicePage.html` emits 7 LWC1057 `value` attribute warnings on `<select>` elements during Rollup build. |
| **P2-SET-001 — Hospital identity & branding** | **Partial** | `HospitalProfile` ([settings_catalog/models.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/models.py#L10-L28)) stores `code`, `legal_name`, `display_name`, `registration_number`, `tax_identifier`, `phone`, `email`, `address`, `currency`, `patient_inactivity_years`. **Missing:** `short_name`, `logo`, `favicon`, `browser_title`, `login_background_image`, brand color tokens, `gstin` field, PDF header/footer templates, and branding cache/invalidation endpoint. |
| **P2-USR-001 — User management & Doctor Master** | **Partial** | `User`, `Role`, `Permission`, `UserRole`, `RolePermission` exist in `apps.accounts`, and `DoctorProfile` has a `OneToOneField(User)` ([settings_catalog/models.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/models.py#L48-L60)). **Missing:** User CRUD/deactivation/role-assignment APIs & UI ([accounts/urls.py](file:///d:/Hospital%20CRM/backend/apps/accounts/urls.py#L1-L10) only exposes `csrf/`, `login/`, `logout/`, `me/`), and transactional auto-create/link of `DoctorProfile` when assigning the Doctor role. |
| **P2-DOC-001 — Doctor portal & free revisit** | **Partial** | `DoctorDelegation` ([doctor_portal/models.py](file:///d:/Hospital%20CRM/backend/apps/doctor_portal/models.py#L8-L31)) and `OPDEncounter` / `ClinicalObservation` ([opd/models.py](file:///d:/Hospital%20CRM/backend/apps/opd/models.py#L12-L79)) exist. **Missing:** Per-doctor revisit duration/unit/effective-date/policy-version, qualifying paid consultation anchor check, timezone-aware inclusive boundary, consultation-only fee waiver + authorized override, and unsaved-edit warning in Doctor Portal UI. |
| **P2-VIT-001 — IPD vital signs & configurable units** | **Partial** | `ClinicalObservation` exists for OPD encounters ([opd/models.py](file:///d:/Hospital%20CRM/backend/apps/opd/models.py#L50-L78)) with hardcoded `CODE_CHOICES` and `unit` string. **Missing:** Settings catalog for vital codes/labels/default & allowed units/UCUM mapping/precision/approved ranges, IPD admission vitals recording, structured BP systolic/diastolic pairing, amendment history, and chronological trend view. |
| **P2-INV-001 — Automatic OPD invoice** | **Partial** | Manual draft/post invoice workflow exists in `apps.invoices` ([invoices/services.py](file:///d:/Hospital%20CRM/backend/apps/invoices/services.py)). **Missing:** Automatic single invoice generation triggered at OPD encounter completion/checkout using effective doctor fee + revisit waiver snapshot + additional charges + tax. |
| **P2-PDF-001 — Invoice & receipt PDFs** | **Missing** | UI uses browser `window.print()` ([invoicePage.js](file:///d:/Hospital%20CRM/frontend/src/modules/invoices/invoicePage/invoicePage.js), [billingPage.js](file:///d:/Hospital%20CRM/frontend/src/modules/billing/billingPage/billingPage.js)). No server-side A4 PDF generation (tax invoice, bill of supply, payment receipt, advance voucher, refund note) with FY-unique serial, page numbers, or authorized signatory exists. |
| **P2-RBAC-001 — Backend authorization hardening** | **Partial** | `HasCRMPermission` ([core/permissions.py](file:///d:/Hospital%20CRM/backend/apps/core/permissions.py#L5-L40)) and object-level doctor checks in `opd/services.py` exist. Needs full endpoint inventory, default-deny verification across all modules/documents/exports, and hospital/department/patient scope hardening + negative RBAC matrix tests. |
| **P2-INT-001 — Integration & production release** | **Partial** | Baseline `DEPLOYMENT_OPERATIONS.md`, `RELEASE_CHECKLIST.md`, `/api/v1/health/`, and `test_e2e_workflows.py` exist. Needs Phase 2 end-to-end verification, configurable `PORT` / Coolify Traefik checks, and post-Phase-2 regression & backup rehearsal. |

---

## 2. Baseline Commands & Actual Exit Codes

| Command | Exit Code | Result |
|---|---|---|
| `backend\.venv\Scripts\python.exe manage.py check` | `0` | `System check identified no issues (0 silenced).` |
| `backend\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run` | `0` | `No changes detected` |
| `backend\.venv\Scripts\python.exe manage.py migrate --check` | `0` | All migrations applied cleanly |
| `backend\.venv\Scripts\python.exe manage.py test --verbosity=1` | `0` | `Ran 44 tests in 58.161s — OK` |
| `frontend: npm test` | `0` | `17 tests, 17 pass, 0 fail` |
| `frontend: npm run build` | `0` | `dist/main.js` built cleanly (7 LWC1057 `<select value=...>` warnings in `invoicePage.html`) |

---

## 3. Migration & Rollback Plan
- **Current Migration Baseline:** All 12 local apps (`accounts`, `core`, `settings_catalog`, `patients`, `reception`, `opd`, `doctor_portal`, `invoices`, `billing`, `ipd`, `discharge`, `patient_record`) are migrated cleanly (`migrate --check` exit code `0`).
- **Phase 2 Migration Strategy:**
  - All Phase 2 schema changes must be **additive** (nullable fields or defaults) so existing rows remain valid without downtime.
  - Before applying any Phase 2 migration in staging/production:
    1. Take a PostgreSQL dump (`pg_dump --format=custom`) and archive `PRIVATE_STORAGE_ROOT`.
    2. Verify `python manage.py makemigrations --check --dry-run`.
    3. Apply `python manage.py migrate`.
- **Rollback Procedure:**
  1. Stop application workers.
  2. Roll back the specific app migration to its pre-Phase-2 baseline (`python manage.py migrate <app_label> <previous_migration>`), or restore the pre-upgrade PostgreSQL dump via `pg_restore --clean --if-exists`.
  3. Redeploy the previous Git commit (`main`) and rebuild `frontend/dist/`.

---

## 4. Permission & Performance Checks
- All collection endpoints use `StandardResultsSetPagination` (`PAGE_SIZE = 25`, [base.py](file:///d:/Hospital%20CRM/backend/config/settings/base.py#L128-L129)).
- `HasCRMPermission` enforces action-level permissions on ViewSets/APIViews; `PatientTimelineView` enforces per-section permissions and bounded `[:page * page_size]` queries.
- No secrets or raw `storage_key` values are exposed in API responses.

---

## 5. Decisions & Unresolved Blockers
- **Decision:** Proceed sequentially through Phase 2 tasks (`P2-UX-001` & `P2-SET-001` are now unblocked).
- **Unresolved Blockers (baseline):** None for `P2-AUD-001`; all 44 backend tests and 17 frontend tests pass.

---

## P2-UX-001 — Modern Responsive UI/UX (`2026-12-11`)
- **Changed Files:**
  - [tokens.css](file:///d:/Hospital%20CRM/frontend/styles/tokens.css): Added semantic surface/focus/status/overlay tokens (`--color-sidebar-bg`, `--color-focus-ring`, `--color-danger-bg`, `--color-warning-bg`, `--color-success-bg`, `--color-info-bg`, `--shadow-overlay`).
  - [layoutShell.html](file:///d:/Hospital%20CRM/frontend/src/modules/shared/layoutShell/layoutShell.html) & [layoutShell.css](file:///d:/Hospital%20CRM/frontend/src/modules/shared/layoutShell/layoutShell.css): Added accessible skip-to-content link, `id="main-content" tabindex="-1"`, Shadow-DOM `:focus-visible` ring, token-based sidebar, and `560px` mobile breakpoint rules.
  - [invoicePage.html](file:///d:/Hospital%20CRM/frontend/src/modules/invoices/invoicePage/invoicePage.html): Removed invalid `value={...}` attributes on `<select>` elements (eliminated all 7 LWC1057 compiler warnings).
  - [toastContainer.css](file:///d:/Hospital%20CRM/frontend/src/modules/shared/toastContainer/toastContainer.css), [invoicePage.css](file:///d:/Hospital%20CRM/frontend/src/modules/invoices/invoicePage/invoicePage.css), [billingPage.css](file:///d:/Hospital%20CRM/frontend/src/modules/billing/billingPage/billingPage.css), [ipdPage.css](file:///d:/Hospital%20CRM/frontend/src/modules/ipd/ipdPage/ipdPage.css), [dischargePage.css](file:///d:/Hospital%20CRM/frontend/src/modules/discharge/dischargePage/dischargePage.css), [patientRecordPage.css](file:///d:/Hospital%20CRM/frontend/src/modules/records/patientRecordPage/patientRecordPage.css): Unified card/button/tab/focus-visible styles onto shared CSS tokens.
- **Verification:** `npm test` (17/17 pass, exit `0`), `npm run build` (`dist/main.js` built in 5.9s with 0 warnings, exit `0`).
- **Migrations:** None (frontend-only). Rollback: `git revert` frontend CSS/HTML changes.

---

## P2-SET-001 — Hospital Identity and Branding (`2026-12-11`)
- **Changed Files & Migration:**
  - [settings_catalog/models.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/models.py) & [0002_hospitalprofile_accent_color_and_more.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/migrations/0002_hospitalprofile_accent_color_and_more.py): Added `short_name`, `browser_title`, `timezone`, `gstin`, `primary_color`, `secondary_color`, `accent_color`, `pdf_header_text`, `pdf_footer_text`, `logo_storage_key`, `favicon_storage_key`, `login_bg_storage_key`.
  - [branding.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/branding.py), [serializers.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/serializers.py), [views.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/views.py), [urls.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/urls.py): Added cached public branding (`GET /api/v1/settings/branding/`), public asset streaming (`GET /api/v1/settings/branding/assets/<asset_type>/`), permission-gated upload (`POST /api/v1/settings/hospitals/<id>/upload-branding/`, `settings.manage`), hex color validation, MIME/size validation, and cache invalidation.
  - [brandingService.js](file:///d:/Hospital%20CRM/frontend/src/services/brandingService.js), [root.js](file:///d:/Hospital%20CRM/frontend/src/modules/app/root/root.js), [root.html](file:///d:/Hospital%20CRM/frontend/src/modules/app/root/root.html), [loginForm](file:///d:/Hospital%20CRM/frontend/src/modules/shared/loginForm/loginForm.js), [layoutShell](file:///d:/Hospital%20CRM/frontend/src/modules/shared/layoutShell/layoutShell.js), [settingsService.js](file:///d:/Hospital%20CRM/frontend/src/services/settingsService.js): Applied branding to browser title, favicon, CSS tokens, login page, sidebar header, and System Settings.
  - [test_branding.py](file:///d:/Hospital%20CRM/backend/tests/test_branding.py): Tests public branding cache + invalidation, upload permission denial (`403`), MIME validation (`400`), and asset streaming.
- **Verification:** `ruff check` (0 errors), `manage.py test tests.test_branding` (2/2 pass, exit `0`), `npm test` (17/17 pass, exit `0`), `npm run build` (0 warnings, exit `0`).
- **Rollback:** `python manage.py migrate settings_catalog 0001_initial` and revert code changes.

---

## P2-USR-001 — User Management and Doctor Master (`2026-12-11`)
- **Changed Files:**
  - [accounts/services.py](file:///d:/Hospital%20CRM/backend/apps/accounts/services.py), [accounts/serializers.py](file:///d:/Hospital%20CRM/backend/apps/accounts/serializers.py), [accounts/views.py](file:///d:/Hospital%20CRM/backend/apps/accounts/views.py), [accounts/urls.py](file:///d:/Hospital%20CRM/backend/apps/accounts/urls.py): Added `/api/v1/auth/users/` (`list`, `create`, `partial_update`, `deactivate`, `reactivate`) and `/api/v1/auth/roles/` gated by `accounts.view` / `accounts.manage`. Assigning the `doctor` role transactionally creates/links/reactivates exactly one `DoctorProfile` via `select_for_update()`, syncs profile fields, preserves historical records on role removal (`is_active=False`), and never exposes passwords.
  - [userService.js](file:///d:/Hospital%20CRM/frontend/src/services/userService.js), [usersPage](file:///d:/Hospital%20CRM/frontend/src/modules/accounts/usersPage/usersPage.js), [routes.js](file:///d:/Hospital%20CRM/frontend/src/router/routes.js), [root.js](file:///d:/Hospital%20CRM/frontend/src/modules/app/root/root.js), [root.html](file:///d:/Hospital%20CRM/frontend/src/modules/app/root/root.html): Added Staff Users & Roles workspace.
  - [test_user_management.py](file:///d:/Hospital%20CRM/backend/tests/test_user_management.py): Tests permission gating, password non-exposure, Doctor Master auto-create/sync/deactivation/reactivation, and user deactivation/reactivation.
- **Verification:** `ruff check` (0 errors), `manage.py test tests.test_user_management` (2/2 pass, exit `0`), `npm test` (17/17 pass, exit `0`), `npm run build` (0 warnings, exit `0`).
- **Migrations:** None (reused existing `User`, `Role`, `UserRole`, `DoctorProfile.user` OneToOne relation). Rollback: `git revert` commit.

---

## P2-DOC-001 — Doctor Portal and Free Revisit (`2026-12-11`)
- **Changed Files & Migrations:**
  - [settings_catalog/models.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/models.py) & [0003_doctorprofile_revisit_duration_and_more.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/migrations/0003_doctorprofile_revisit_duration_and_more.py): Added `revisit_duration`, `revisit_unit`, `revisit_effective_date`, `revisit_policy_version` to `DoctorProfile`.
  - [opd/models.py](file:///d:/Hospital%20CRM/backend/apps/opd/models.py) & [0002_opdencounter_allergies_snapshot_and_more.py](file:///d:/Hospital%20CRM/backend/apps/opd/migrations/0002_opdencounter_allergies_snapshot_and_more.py): Added `allergies_snapshot`, `orders_notes`, `original_consultation_fee`, `revisit_waiver_amount`, `effective_consultation_fee`, `is_free_revisit`, `revisit_policy_version`, `anchor_encounter`, `fee_override_reason`.
  - [revisit.py](file:///d:/Hospital%20CRM/backend/apps/doctor_portal/revisit.py), [opd/services.py](file:///d:/Hospital%20CRM/backend/apps/opd/services.py), [opd/serializers.py](file:///d:/Hospital%20CRM/backend/apps/opd/serializers.py), [opd/views.py](file:///d:/Hospital%20CRM/backend/apps/opd/views.py): Implemented inclusive local-date free-revisit eligibility (same patient & doctor, anchored to finalized paid non-cancelled/no-show consultation, consultation-only waiver), `POST /api/v1/opd/encounters/{id}/fee-override/` (`opd.override_fee` / `opd.manage_all`), and `waiting_minutes` on `OPDQueueItemSerializer`.
  - [doctorPage](file:///d:/Hospital%20CRM/frontend/src/modules/doctor/doctorPage/doctorPage.js) & [settingsService.js](file:///d:/Hospital%20CRM/frontend/src/services/settingsService.js): Added responsive left-queue / right-workspace layout, on-selection chart loading, allergies/vitals/orders display, free-revisit badge, and unsaved-edit warning.
  - [test_revisit_policy.py](file:///d:/Hospital%20CRM/backend/tests/test_revisit_policy.py): Tests inclusive Day 7 boundary, Day 8 paid revisit, non-reanchoring of free revisits, different-doctor paid revisit, and authorized fee override.
- **Verification:** `ruff check` (0 errors), `manage.py test tests.test_revisit_policy tests.test_doctor_portal tests.test_opd` (8/8 pass, exit `0`), `npm test` (17/17 pass, exit `0`), `npm run build` (0 warnings, exit `0`).
- **Rollback:** `python manage.py migrate opd 0001_initial && python manage.py migrate settings_catalog 0002_hospitalprofile_accent_color_and_more` and revert code changes.

---

## P2-VIT-001 — IPD Vital Signs and Configurable Units (`2026-12-11`)
- **Changed Files & Migrations:**
  - [settings_catalog/models.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/models.py) & [0004_vitalsigndefinition.py](file:///d:/Hospital%20CRM/backend/apps/settings_catalog/migrations/0004_vitalsigndefinition.py): Added `VitalSignDefinition` (code, label, data_type incl. `bp_pair`, default/allowed units, UCUM code, precision, min/max approved ranges, LOINC code).
  - [ipd/models.py](file:///d:/Hospital%20CRM/backend/apps/ipd/models.py) & [0002_ipdvitalsign_ipdvitalsignamendment_and_more.py](file:///d:/Hospital%20CRM/backend/apps/ipd/migrations/0002_ipdvitalsign_ipdvitalsignamendment_and_more.py): Added `IPDVitalSign` (preserving `unit_snapshot` and `ucum_code_snapshot`) and `IPDVitalSignAmendment`.
  - [vitals_services.py](file:///d:/Hospital%20CRM/backend/apps/ipd/vitals_services.py), [ipd/serializers.py](file:///d:/Hospital%20CRM/backend/apps/ipd/serializers.py), [ipd/views.py](file:///d:/Hospital%20CRM/backend/apps/ipd/views.py), [ipd/urls.py](file:///d:/Hospital%20CRM/backend/apps/ipd/urls.py): Implemented `GET/POST /api/v1/ipd/admissions/<id>/vitals/`, `POST /api/v1/ipd/vitals/<id>/amend/`, and ABDM FHIR Observation bundle `GET /api/v1/ipd/admissions/<id>/vitals/fhir/`.
  - [ipdService.js](file:///d:/Hospital%20CRM/frontend/src/services/ipdService.js), [settingsService.js](file:///d:/Hospital%20CRM/frontend/src/services/settingsService.js), [ipdPage.js](file:///d:/Hospital%20CRM/frontend/src/modules/ipd/ipdPage/ipdPage.js), [ipdPage.html](file:///d:/Hospital%20CRM/frontend/src/modules/ipd/ipdPage/ipdPage.html): Added Vital Sign Units settings category and IPD stay Vital Signs & Trends UI with structured BP & amendment modals.
  - [test_ipd_vitals.py](file:///d:/Hospital%20CRM/backend/tests/test_ipd_vitals.py): Tests unit validation, structured BP validation, historical unit preservation after catalog change, amendment history, and FHIR Observation bundle.
- **Verification:** `ruff check` (0 errors), `manage.py test tests.test_ipd_vitals tests.test_ipd` (3/3 pass, exit `0`), `npm test` (17/17 pass, exit `0`), `npm run build` (0 warnings, exit `0`).
- **Rollback:** `python manage.py migrate ipd 0001_initial && python manage.py migrate settings_catalog 0003_doctorprofile_revisit_duration_and_more` and revert code changes.

---

## P2-INV-001 — Automatic OPD Invoice (`2026-12-11`)
- **Changed Files & Migration:**
  - [invoices/models.py](file:///d:/Hospital%20CRM/backend/apps/invoices/models.py) & [0002_invoice_appointment_invoice_doctor_invoice_encounter_and_more.py](file:///d:/Hospital%20CRM/backend/apps/invoices/migrations/0002_invoice_appointment_invoice_doctor_invoice_encounter_and_more.py): Added `encounter` (`OneToOneField`, DB uniqueness), `appointment`, `doctor`, `policy_snapshot` on `Invoice`, and `line_type` on `InvoiceLine`.
  - [opd_auto.py](file:///d:/Hospital%20CRM/backend/apps/invoices/opd_auto.py), [invoices/serializers.py](file:///d:/Hospital%20CRM/backend/apps/invoices/serializers.py), [opd/services.py](file:///d:/Hospital%20CRM/backend/apps/opd/services.py), [opd/views.py](file:///d:/Hospital%20CRM/backend/apps/opd/views.py): Implemented `generate_opd_invoice_for_encounter` using `select_for_update(of=("self",))` inside `transaction.atomic()`, auto-triggered on `finalize_encounter` when an active `InvoiceSequence` exists, plus idempotent `POST /api/v1/opd/encounters/{id}/generate-invoice/`. Invoice creation does not mark payment; issued invoices are immutable (`409` on `PATCH`).
  - [test_auto_opd_invoice.py](file:///d:/Hospital%20CRM/backend/tests/test_auto_opd_invoice.py): Tests auto-invoice on OPD finalization, outstanding balance preservation, idempotent retry, immutability, and free-revisit consultation waiver with billed lab charge.
- **Verification:** `ruff check` (0 errors), `manage.py test tests.test_auto_opd_invoice tests.test_opd tests.test_invoices` (9/9 pass, exit `0`).
- **Rollback:** `python manage.py migrate invoices 0001_initial` and revert code changes.

---

## P2-PDF-001 — Invoice and Receipt PDFs (`2026-12-11`)
- **Changed Files:**
  - [pdf.py](file:///d:/Hospital%20CRM/backend/apps/invoices/pdf.py): Dependency-free A4 PDF 1.4 generator (`SimpleA4PdfBuilder`) supporting multipage `Page X of Y`, hospital branding/GSTIN, `TAX INVOICE` / `BILL OF SUPPLY` / `PATIENT BILL` per `INVOICE_RULES.md`, `PAYMENT RECEIPT`, `ADVANCE RECEIPT VOUCHER`, `CREDIT NOTE` / `DEBIT NOTE`, `REFUND VOUCHER`, `REPRINT` header, and authorized signatory.
  - [invoices/views.py](file:///d:/Hospital%20CRM/backend/apps/invoices/views.py) & [billing/views.py](file:///d:/Hospital%20CRM/backend/apps/billing/views.py): Added `GET /api/v1/invoices/<id>/pdf/`, `GET /api/v1/invoices/<id>/adjustments/<adj_id>/pdf/`, `GET /api/v1/billing/payments/<id>/pdf/`, and `GET /api/v1/billing/refunds/<id>/pdf/` gated by `invoices.view` / `billing.view` with `AuditEvent` logging.
  - [invoicePage.js](file:///d:/Hospital%20CRM/frontend/src/modules/invoices/invoicePage/invoicePage.js), [invoicePage.html](file:///d:/Hospital%20CRM/frontend/src/modules/invoices/invoicePage/invoicePage.html), [billingPage.js](file:///d:/Hospital%20CRM/frontend/src/modules/billing/billingPage/billingPage.js), [billingPage.html](file:///d:/Hospital%20CRM/frontend/src/modules/billing/billingPage/billingPage.html): Added `Download A4 PDF` links.
  - [test_pdfs.py](file:///d:/Hospital%20CRM/backend/tests/test_pdfs.py): Tests `401`/`403` gating, multipage (`Page 1 of 2` / `Page 2 of 2`), `REPRINT`, `TAX INVOICE` vs `BILL OF SUPPLY`, Credit Note, Payment Receipt, Advance Voucher, and Refund PDFs.
- **Verification:** `manage.py test tests.test_pdfs` (1/1 pass, exit `0`), `npm test` (17/17 pass, exit `0`), `npm run build` (0 warnings, exit `0`).
- **Migrations:** None. **Note:** CA review required before production tax/compliance sign-off per `INVOICE_RULES.md`.

---

## P2-RBAC-001 — Backend Authorization Hardening (`2026-12-11`)
- **Changed Files:**
  - [core/permissions.py](file:///d:/Hospital%20CRM/backend/apps/core/permissions.py#L21-L22): Hardened `HasCRMPermission` to **default-deny** when `required_permission` or `permission_map[action]` is absent (unless `allow_authenticated_without_permission = True` is explicitly set).
  - [test_rbac_hardening.py](file:///d:/Hospital%20CRM/backend/tests/test_rbac_hardening.py): Verified default-deny on unmapped views, `403` across all 15 protected resource endpoints for zero-permission users, cross-doctor IDOR denial on OPD encounters and Doctor Portal summaries, and cross-patient document download isolation (`404`).
- **Verification:** `ruff check` (0 errors), `manage.py test tests.test_rbac_hardening` (3/3 pass, exit `0`).
- **Migrations:** None. Rollback: `git revert` commit.

---

## P2-INT-001 — Integration and Production Release (`2026-12-11`)
- **Changed Files (Integration Verification):**
  - [test_foundation.py](file:///d:/Hospital%20CRM/backend/tests/test_foundation.py): Updated `_ConflictView` with `allow_authenticated_without_permission = True` for default-deny RBAC compatibility.
  - [test_e2e_workflows.py](file:///d:/Hospital%20CRM/backend/tests/test_e2e_workflows.py): Updated `test_e2e_reception_opd_invoice_payment_and_timeline` to verify both the auto-generated OPD consultation invoice (`500.00`) and split payment allocation (`1025.00`).
- **Full Regression & Build Verification:**
  - `manage.py check`: `0` issues (exit `0`).
  - `manage.py makemigrations --check --dry-run`: `No changes detected` (exit `0`).
  - `manage.py migrate --check`: all migrations applied (exit `0`).
  - `manage.py test --verbosity=1`: **55/55 tests passed** in `51.985s` (exit `0`).
  - `frontend: npm test`: **17/17 tests passed** (exit `0`).
  - `frontend: npm run build`: `dist/main.js` built in `3s` with **0 warnings** (exit `0`).
- **Deployment / Operations Notes:**
  - Health endpoint verified at `GET /api/v1/health/`.
  - Backup/restore, upgrade/rollback, and environment variable requirements documented in [DEPLOYMENT_OPERATIONS.md](file:///d:/Hospital%20CRM/docs/DEPLOYMENT_OPERATIONS.md) and [RELEASE_CHECKLIST.md](file:///d:/Hospital%20CRM/docs/RELEASE_CHECKLIST.md).
  - **Unresolved Blockers for Production Go-Live:** Hospital UAT sign-off, CA review of GST/invoice rules (`phase2_factory/docs/INVOICE_RULES.md`), and target-infra backup/restore drill remain required before live clinical/financial cutover.
