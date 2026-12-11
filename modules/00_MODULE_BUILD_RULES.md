# Common Module Build Prompt

Implement the named module in the existing Healthcare CRM repository.

First inspect repository structure and existing patterns. Do not overwrite working code blindly. Follow `factory/FACTORY_RULES.md`, `architecture/API_CONVENTIONS.md`, `database/DATABASE_DESIGN.md`, and `quality/DEFINITION_OF_DONE.md`.

For this module:
- Backend: models, migrations, serializers, service layer, views/viewsets, URLs, permissions, filters, tests.
- Frontend: standalone LWC OSS components/pages, shared components, API service methods, validation and responsive CSS.
- Documentation: module workflow, API endpoints, permissions, configuration, test evidence.
- No dummy data, mock success, placeholder buttons or unimplemented TODO flows.
- Use transactions for multi-step operations; audit sensitive actions.
- Do not fetch unnecessary data. Add pagination and focused summary endpoints.
- Run all relevant quality gates and report exact commands/results.
- Finish all acceptance criteria before marking complete.
