# Task INV-001 — Invoice

Implement invoice draft, line items, server-side pricing, discounts/adjustments, tax calculation, invoice numbering, posting and void/credit-note workflow.
Store decimal amounts and tax/price snapshots. Posted invoice data is immutable except through explicit credit/debit adjustment workflows. Allocate invoice source to OPD visit or IPD admission as applicable.
UI: invoice builder, line editor, totals preview, review/post confirmation, printable invoice view.
Acceptance: server recalculates all totals, sequence concurrency safe, duplicate posting prevented, audit and tests.
