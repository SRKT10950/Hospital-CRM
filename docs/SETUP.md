# Local Development Setup (Without Docker)

## Prerequisites
- Python 3.11+
- Node.js 20+ and npm
- PostgreSQL 15+ running locally

## 1. Environment Configuration
Copy `.env.example` to `.env` in the repository root and update values for your local PostgreSQL instance:

```powershell
Copy-Item .env.example .env
```

Never commit `.env` or real secrets to version control.

## 2. Database Setup (PostgreSQL)
Create the database and user referenced by `DATABASE_URL` in `.env` (for example `healthcare_crm` and `app_user`).

## 3. Backend Setup (Django + DRF)
```powershell
py -3 -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements\development.txt
```

Run migrations and system checks from `backend\`:
```powershell
cd backend
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate
```

Create an initial admin user (no demo accounts are seeded automatically):
```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
```

Start the backend API server:
```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

### Backend Tests & Checks
```powershell
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe manage.py check --settings=config.settings.test
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.settings.test
.\.venv\Scripts\python.exe manage.py test --settings=config.settings.test
```

## 4. Frontend Setup (Standalone LWC OSS)
```powershell
cd frontend
npm install
npm run build
npm test
```

Start the frontend dev server (serves on `http://localhost:5173`, matching `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` in `.env.example`):
```powershell
npm run dev
```

## API Foundation Endpoints (`/api/v1/`)
- `GET /api/v1/health/` — Unauthenticated health check verifying database connectivity
- `GET /api/v1/auth/csrf/` — Issue CSRF cookie for SPA clients
- `POST /api/v1/auth/login/` — Session login (`username`, `password`)
- `POST /api/v1/auth/logout/` — Session logout
- `GET /api/v1/auth/me/` — Current authenticated user profile, roles, and permissions
