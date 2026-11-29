# VitalTrack

A web-based student health record system for school clinics, built with Django and PostgreSQL (Supabase).
School nurses manage student health records; administrators oversee clinic data.

## Features

**Standard features (PD1):** account registration, login/logout, role-based dashboards (School Nurse / Administrator), user profile.

**Core feature (PD2): Student Health Profiles and Clinic Visit Records**

| | School Nurse | Administrator |
|---|---|---|
| Student health profiles (student + conditions + allergies) | Create, read, update, archive/restore, delete archived | Read and search only |
| Clinic visit logs (symptoms, treatment, date) | Create, read; edit/delete only visits they logged | Read and search only |
| Search and filter | Name, allergy, condition, grade, include archived | Same |

Business rules enforced: BR-02 (one health profile per student), BR-05 (visit date not in the future),
BR-07 (only nurses change clinic records), BR-09 (archived students hidden by default), BR-12 (valid grade levels).
Every student, health profile update and visit is linked to the user who created it.

## Setup

1. Clone the repository and create a virtual environment:
   ```bash
   python -m venv venv
   venv\Scripts\activate        # Windows
   source venv/bin/activate     # macOS / Linux
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in your Supabase (PostgreSQL) credentials:
   ```
   SECRET_KEY=...
   DEBUG=True
   DB_NAME=postgres
   DB_USER=...
   DB_PASSWORD=...
   DB_HOST=...
   DB_PORT=5432
   DB_SSLMODE=require
   ```
3. Apply migrations and create an administrator:
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   ```
4. Run the server: `python manage.py runserver` and open http://127.0.0.1:8000/
5. Register a nurse account at `/accounts/signup/`. Superusers are created as Administrators.

## Tests

```bash
python manage.py test
```