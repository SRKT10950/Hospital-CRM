# Backend scripts

Keep operational scripts separate from Django request handlers:
- `check_environment.py`: validate required environment variables and connectivity.
- `backup_database.ps1` / `.sh`: operator-run PostgreSQL backup using pg_dump.
- `restore_database.ps1` / `.sh`: operator-run restore procedure; test in non-production first.
- `run_quality_checks.ps1`: Django checks, migration check, tests and frontend build.

Scripts must fail fast, return non-zero on error, avoid printing secrets, and require explicit confirmation for destructive operations. Add scripts only when the repository's actual settings and deployment approach are known.
