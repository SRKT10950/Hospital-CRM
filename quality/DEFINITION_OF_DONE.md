# Global Quality Gates

## Backend
- `python manage.py check`
- `python manage.py makemigrations --check --dry-run`
- `python manage.py migrate --check`
- `python manage.py test`
- API tests for authenticated, unauthenticated, forbidden, invalid input and valid workflows.
- Permission tests for every role and patient/object boundary.

## Frontend
- Production build succeeds.
- LWC components have explicit public API and avoid direct DOM manipulation unless required by LWC OSS patterns.
- Loading, empty, validation, error and success states are implemented.
- Keyboard navigation, focus visibility, labels and responsive layout verified.

## Data and security
- No plaintext passwords, secrets, card data or CVV.
- Money stored as decimal; server computes totals.
- Sensitive reads and state transitions audited.
- Patient data not exposed in broad list endpoints.
- Pagination and query limits on collection APIs.
- Backup and restore tested before go-live.

## Workflow scenarios
1. Register patient → reception check-in → OPD queue → doctor completes encounter.
2. OPD service → draft invoice → post invoice → payment → receipt.
3. Admit patient → assign bed → transfer bed → add charges → discharge → release bed.
4. Authorized staff opens patient timeline; unauthorized staff is denied and access is audited.
