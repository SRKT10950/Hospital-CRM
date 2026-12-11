# Factory rules
- Preserve existing data, APIs and working modules; use reviewed additive migrations and backup/rollback plans.
- LWC OSS only, no Salesforce runtime; DRF and PostgreSQL remain source of truth.
- No hardcoded secrets, fake responses, demo records, placeholder buttons or unnecessary API calls.
- Use paginated scoped queries, select_related/prefetch_related where justified, debounced searches and targeted refresh. Never preload entire patient charts.
- Enforce backend permissions from first implementation; audit sensitive actions without logging secrets or unnecessary patient data.
- Use Decimal for money, UUID public identifiers where compatible, atomic transactions and idempotency.
- Test actual functionality, negative permissions, responsive UI, migrations and regressions. Use synthetic fixtures only in isolated tests.
- Do not claim clinical or tax compliance without qualified review. Document decisions, blockers and evidence.
