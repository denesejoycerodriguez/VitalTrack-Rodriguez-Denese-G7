# VitalTrack

A web-based student health record system for school clinics. School nurses keep student health profiles, clinic visits, medication logs and immunization records; administrators review the data and run compliance and trend reports.

**Live site:** https://vitaltrack-g7.onrender.com
*(Free hosting sleeps when idle, so the first load can take about a minute.)*

## Features

| | School Nurse | Administrator |
|---|---|---|
| Student health profiles (conditions, allergies) | Create, update, archive, restore, delete archived | View and search |
| Clinic visits | Log; edit or delete own | View and search |
| Medication (prescriptions and doses) | Add prescriptions; log doses; edit or delete own doses | View and search |
| Immunizations (with per-grade required vaccines) | Record, edit, delete | View and search |
| Reports: medication compliance, immunization compliance, visit trends | No | Yes |
| Accounts | Own profile and password | Approve users, change roles, edit required vaccines |

Other highlights: role-based dashboards, pop-up forms with full-page fallbacks, search and pagination, validation of business rules, custom 403/404/500 pages and CSRF protection.

## Test accounts (test passwords only)

| Role | Username | Password |
|---|---|---|
| Administrator | `[admin username]` | `[admin test password]` |
| School Nurse | `[nurse username]` | `[nurse test password]` |

New sign-ups stay inactive until an administrator approves them (Manage users > "Approve selected accounts"), so please use the accounts above.

## Tech stack

Django 6.1 (templates), PostgreSQL on Supabase, Bootstrap 5, gunicorn, WhiteNoise, hosted on Render.

## Run locally

1. Clone the repository and create a virtual environment:
   ```bash
   python -m venv venv
   venv\Scripts\activate          # Windows
   source venv/bin/activate       # macOS / Linux
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill it in (never commit `.env`):
   ```
   SECRET_KEY=generate-a-long-random-string
   DEBUG=True
   DB_NAME=postgres
   DB_USER=postgres.your-project-ref
   DB_PASSWORD=your-database-password
   DB_HOST=your-pooler-host.pooler.supabase.com
   DB_PORT=5432
   DB_SSLMODE=require
   ```
3. Create the tables and an administrator, then optionally add sample data:
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py seed_demo        # needs at least one active nurse account
   ```
4. Start the server: `python manage.py runserver` and open http://127.0.0.1:8000/

## Run the tests

```bash
python manage.py test --settings=config.settings_test    # fast, uses in-memory SQLite
python manage.py test                                     # uses the database in your .env
```

## Deployment (Render + Supabase)

1. **Supabase:** copy the Session pooler connection details (host, `postgres.<project-ref>` user, port 5432).
2. **Render:** New > Web Service > connect this repository, branch `main`.
   - Build command: `bash build.sh`
   - Start command: `gunicorn config.wsgi:application`
   - Instance type: Free
3. **Environment variables:** `SECRET_KEY` (new random value), `DEBUG=False`, `USE_HTTPS=True`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT=5432`, `DB_SSLMODE=require`. The Render domain is added to the allowed hosts and CSRF trusted origins automatically.
4. **Deploy.** `build.sh` installs packages, collects static files and applies migrations.
5. Create the test accounts (`createsuperuser` and a nurse) and run `python manage.py seed_demo` against the same database.
6. Open the live site in a private window and check login, the core features and the custom 404 page.

## Project structure

```
accounts/    registration, login, profile, password change, user admin
clinic/      students, visits, medication, immunizations, reports
dashboard/   role-based dashboards
config/      settings, URLs, WSGI
templates/   Django templates (pages, pop-up forms, error pages)
static/      CSS, JavaScript, vendored Bootstrap
docs/        SRS and project reports
build.sh     Render build script
```

## Branching

`main` holds stable code only. `develop` is the integration branch. Work happens on `feature/`, `fix/`, `hardening/`, `test/`, `deploy/` and `docs/` branches, merged by pull request into `develop`, then released from `develop` into `main`.

## Documents

Final SRS and development reports are in the [`docs/`](docs) folder.