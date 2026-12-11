# Task PR-001 — Patient Record

Implement unified patient chart/timeline as a read model linking patient master, OPD encounters, IPD admissions, discharge documents, invoices, payments/receipts and permitted attachments.
Use sections, date filters and pagination. Do not return all history in one response. Apply purpose-limited access and record sensitive chart access. Documents use private storage keys and authorized download endpoints; never expose raw storage paths.
UI: patient banner, timeline, tabs/sections, filters, document list and print/export where authorized.
Acceptance: cross-module links correct, permissions enforced per section, access audit, bounded queries and tests.
