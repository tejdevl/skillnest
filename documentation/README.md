# SkillNest

SkillNest is a foundation for a job portal and freelance marketplace. The React app has a home page, sample job and project listings, skill filters, and placeholder login and registration pages. Django supplies email-based accounts, an admin interface, JWT token endpoints, and a public health endpoint.

## Setup on Windows with PowerShell

Install Python 3.13, Node.js 24 LTS, and PostgreSQL 16 or newer. Use the commands below from the SkillNest repository root. If `py -3.13` is unavailable or resolves the wrong installation, run the full path to your Python 3.13 executable in its place, for example `& 'C:\Path\To\Python313\python.exe' -m venv .venv`.

### Backend

Follow the [PostgreSQL creation guide](documentation/postgresql.md) to create the database and its login role. Then run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Copy-Item backend/.env.example backend/.env
.\.venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Run `Copy-Item` only on first setup. Open `backend/.env` and enter the generated key as `DJANGO_SECRET_KEY` and the password chosen in PostgreSQL as `POSTGRES_PASSWORD`. Quote values that contain spaces or comment characters. The environment file is local and is ignored by Git. The examples use loopback addresses and local development settings.

```powershell
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py createsuperuser
.\.venv\Scripts\python.exe backend/manage.py runserver
```

`check` validates the Django configuration. `migrate` applies the checked-in schema, including the custom account model. `createsuperuser` prompts for an email and password and grants access to the Django admin. `runserver` starts the API at http://127.0.0.1:8000. The admin is at http://127.0.0.1:8000/admin/.

### Frontend

Open a second PowerShell window at the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open http://localhost:5173. `npm.cmd ci` installs the versions recorded in the lockfile, and `npm.cmd run dev` starts Vite with live updates. To override the API URL, copy `frontend/.env.example` to `frontend/.env` and update `VITE_API_BASE_URL`. Vite exposes this setting to the browser, so keep credentials in the backend environment.

## Checks

From the repository root:

```powershell
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe backend/manage.py test accounts
Invoke-RestMethod http://127.0.0.1:8000/api/health/
npm.cmd --prefix frontend run build
```

The migration check compares the models with committed migrations. The test runner creates a temporary PostgreSQL database for the account and JWT tests. See the [PostgreSQL guide](documentation/postgresql.md) for the local test role permission. The health request requires `runserver` in another terminal and verifies API liveness. The frontend build compiles the production assets into `frontend/dist/`.

## Where to make changes

| Path | What it contains |
| --- | --- |
| `backend/config/settings.py` | Environment loading, PostgreSQL, installed apps, REST settings, and CORS |
| `backend/config/urls.py` | Admin, health, and JWT routes |
| `backend/accounts/` | Custom user model, manager, admin forms, initial schema, and tests |
| `backend/{companies,skills,jobs,applications,freelancing,messaging,notifications,reviews}/` | Django app packages for future domain features |
| `frontend/src/main.jsx` | React entry point and routes |
| `frontend/src/{layouts,components,pages}/` | Shared application shell, listing cards, and screens |
| `frontend/src/utils/opportunities.js` | Sample jobs, projects, and skill tags |
| `frontend/src/services/api.js` | Shared Axios client for future API integration |
| `documentation/` | PostgreSQL instructions and a Postman collection |

A `MEMBER` can eventually seek jobs, freelance, and post projects as an individual client. `RECRUITER` represents a recruiting account. Django handles administrative access through `is_staff`, `is_superuser`, and model permissions independently of these roles.

Import [the Postman collection](documentation/SkillNest.postman_collection.json) to try the health and token endpoints. Use an account created in Django admin or with `createsuperuser`. Keep credential and token values local in Postman. Before pushing to GitHub, use `git status --short` to review the files being shared. The included examples are safe to track.

Public registration, browser sign-in, live listings, applications, and skill-based recommendations are future work.
