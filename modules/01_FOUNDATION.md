# Task FND-001 — Foundation

Build the working Django DRF + standalone LWC OSS foundation.
Backend: Django project, environment-based settings, PostgreSQL, DRF, auth, role/permission primitives, health endpoint, audit base, API versioning, CORS/CSRF policy, structured errors.
Frontend: LWC OSS app shell, router, login/logout, API client with auth handling, shared layout, navigation permission filtering, global CSS tokens.
Provide `.env.example`; never commit secrets. Support local development without Docker. Do not create demo accounts or sample records.
Acceptance: fresh setup documented; migrations and checks pass; unauthenticated protected API denied; login/logout works; frontend builds.
