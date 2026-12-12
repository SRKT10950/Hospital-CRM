# Coolify & Local Network Deployment Guide

## Architecture
- **Frontend (`nginx:1.27-alpine`)**: Serves the compiled LWC OSS app and reverse-proxies `/api/`, `/admin/`, and `/static/` to `http://backend:8000` on the same origin. Any PC/tablet on the hospital LAN can open `http://<SERVER_IP>:3000` with no CORS issues.
- **Backend (`python:3.12-slim` + Gunicorn)**: Runs Django REST Framework in production mode (`config.settings.production`). Automatically runs migrations (`RUN_MIGRATIONS=true`), seeds permissions/roles (`SEED_ROLES=true`), collects static files, and persists uploaded branding/documents in the `private_storage` volume.
- **Database (Existing PostgreSQL by default)**: Connects to your existing PostgreSQL server. A bundled PostgreSQL container is also available under the optional `local-db` profile.

---

## 1. Deploy on Coolify (Docker Compose)
1. In Coolify, create a **New Resource → Docker Compose** pointing at this repository (`UAT` or `main` branch).
2. Set the Compose file path to `/docker-compose.yml`.
3. Configure the environment variables below in Coolify's **Environment Variables** tab.
4. Expose the `frontend` service on port `80` (or access it directly via the LAN port `${APP_PORT:-3000}`, e.g. `http://192.168.1.50:3000`).
5. Click **Deploy**.

---

## 2. Configure an Existing PostgreSQL Database (Choose Option A or B)

### Option A — Connection String (`DATABASE_URL`)
```env
DATABASE_URL=postgresql://db_user:db_password@192.168.1.10:5432/hospital_crm
```
*(Optional: add `DB_SSLMODE=require` if your PostgreSQL server enforces TLS.)*

### Option B — Individual Variables
```env
DB_HOST=192.168.1.10
DB_PORT=5432
DB_NAME=hospital_crm
DB_USER=db_user
DB_PASSWORD=your_strong_password
DB_SSLMODE=disable
```

### Safe Startup Flags for Existing Databases
- `RUN_MIGRATIONS=true` *(default)* — applies pending Django migrations on container startup. Set to `false` if you manage migrations manually.
- `SEED_ROLES=true` *(default)* — idempotently creates the 34 CRM permissions and 6 standard roles (`Doctor`, `Receptionist`, `Hospital Admin`, `System Admin`, `Nurse`, `Finance`).

### Option C — Bundled Fresh PostgreSQL (Optional)
If you want Compose to run a new PostgreSQL 16 container instead of an existing DB:
```env
COMPOSE_PROFILES=local-db
DB_HOST=db
DB_PORT=5432
DB_NAME=healthcare_crm
DB_USER=app_user
DB_PASSWORD=your_strong_password
```

---

## 3. Local Network (LAN) Environment Variables

```env
SECRET_KEY=<generate-a-long-random-string>
ALLOWED_HOSTS=*
# Include every LAN URL or domain users will open in their browser
CSRF_TRUSTED_ORIGINS=http://192.168.1.50:3000,http://hospital-crm.local:3000
CORS_ALLOWED_ORIGINS=http://192.168.1.50:3000,http://hospital-crm.local:3000

# Plain HTTP on local network: keep false.
# Behind HTTPS (Coolify domain + Let's Encrypt): set both to true.
SESSION_COOKIE_SECURE=false
CSRF_COOKIE_SECURE=false

# Port exposed on the host for LAN access
APP_PORT=3000

# Branding (used at frontend build time & as backend fallback)
CRM_API_BASE_URL=/api/v1
HOSPITAL_DISPLAY_NAME=City Care Hospital
HOSPITAL_SHORT_NAME=City Care
```

## 4. Create the First Admin User (Automatic via Env)
Set these optional environment variables in Coolify (the account is created only once if `ADMIN_USERNAME` does not already exist, and is automatically assigned the `system_admin` role):
```env
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your_strong_admin_password
ADMIN_EMAIL=admin@hospital.local
ADMIN_FULL_NAME=System Admin
```
Alternatively, you can create one manually in Coolify's terminal for the `backend` container:
```sh
python manage.py createsuperuser
```
Then sign in at `http://<SERVER_IP>:3000`, open **Users & Roles**, and assign the seeded roles (`System Admin`, `Hospital Admin`, `Doctor`, `Receptionist`, `Nurse`, `Finance`) to staff accounts.

## 5. Firewall Check (LAN Access)
Ensure the Coolify server allows inbound TCP traffic on `APP_PORT` (default `3000`) from your hospital LAN subnet (e.g. `sudo ufw allow from 192.168.1.0/24 to any port 3000 proto tcp`).
