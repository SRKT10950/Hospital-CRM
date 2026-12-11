# Task BIL-001 — Billing and Payments

Implement payment collection, split payment allocation if enabled, payment methods, receipts, refunds, credit notes and reconciliation. Payment provider callbacks must be authenticated and idempotent. Do not store card number or CVV.
UI: patient outstanding balance, collect payment, allocate payment, receipt, refund request/approval, daily collection summary.
Acceptance: cannot over-allocate payment, payment/invoice balances reconcile, duplicate callback safe, permissions/audit/tests.
