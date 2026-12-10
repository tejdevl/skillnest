# SkillNest

SkillNest is a foundation for a job portal and freelance marketplace. Members and recruiters can register, log in, access a dashboard, and manage their own profile. The public home, jobs, and projects pages use sample listings and support skill filters.

## Setup on Windows with PowerShell

Install Python 3.13, Node.js 24 LTS, and PostgreSQL 16 or newer. Use the commands below from the SkillNest repository root. If `py -3.13` is unavailable or resolves the wrong installation, run the full path to your Python 3.13 executable in its place, for example `& 'C:\Path\To\Python313\python.exe' -m venv .venv`.

### Backend

For an existing setup, keep your current `backend/.env` and PostgreSQL database. In `backend/.env`, set `AUTH_COOKIE_SECURE=False` if you run Django in debug mode over local HTTP. Then run the migration and server commands below.

On first setup, follow the [PostgreSQL creation guide](documentation/postgresql.md) to create the database and login role. From PowerShell, create the Python environment and local configuration.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Copy-Item backend/.env.example backend/.env
.\.venv\Scripts\python.exe -c "from pathlib import Path; from secrets import token_hex; p = Path('backend/.env'); p.write_text(p.read_text().replace('DJANGO_SECRET_KEY=' + chr(10), 'DJANGO_SECRET_KEY=' + token_hex(48) + chr(10), 1))"
```

The last command populates the blank secret key in the copied file. Open `backend/.env` and set `POSTGRES_PASSWORD` to the password you chose in PostgreSQL. Quote values that contain spaces or comment characters. Git ignores the local environment file.

```powershell
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py runserver
```

`check` validates the Django configuration. `migrate` adds the `UserProfile` table and SimpleJWT's outstanding and blacklisted refresh token tables. Existing accounts keep their data and can edit a profile as soon as they log in. `runserver` starts the API at http://127.0.0.1:8000. For Django admin access, run `createsuperuser` in another terminal and open http://127.0.0.1:8000/admin/.

### Frontend

Open a second PowerShell window at the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open http://localhost:5173. `npm.cmd ci` installs the versions recorded in the lockfile. Vite proxies `/api/` to Django so the browser sees the frontend and API on the same origin. If an existing `frontend/.env` sets an absolute `VITE_API_BASE_URL`, change it to `/api/` for this setup.

For HTTPS deployments, serve the built React app and forward `/api/` to Django on the same origin. Preserve the original host and configure Django to recognize HTTPS at your trusted proxy. Use `DJANGO_DEBUG=False` so auth, CSRF, and Django admin session cookies require HTTPS. If you serve the API from a separate same-site origin, set `VITE_API_BASE_URL` to that API URL and add the exact frontend origin to both `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` on the backend.

## Authentication API

| Method and path | What it does |
| --- | --- |
| `POST /api/auth/register/` | Creates an account from `first_name`, optional `last_name`, `email`, `role`, `password`, and `password_confirm`. The public roles are `MEMBER` and `RECRUITER`. |
| `GET /api/auth/csrf/` | Sets the CSRF cookie and returns a masked `csrfToken` for the `X-CSRFToken` header. |
| `POST /api/auth/token/` | Takes email and password. Browser requests return an access token and user details and set an HttpOnly refresh cookie. |
| `POST /api/auth/token/refresh/` | Issues a new access token, replaces the refresh cookie, and blacklists the used refresh token. |
| `POST /api/auth/logout/` | Revokes the current refresh token and clears its cookie. The frontend clears its access token. Previously issued access tokens expire after five minutes. |
| `GET /api/auth/me/` | Returns the signed-in user's account and profile with bearer authentication. |
| `PATCH /api/auth/me/` | Updates the signed-in user's first name, last name, headline, location, education, and bio with bearer authentication. Email, role, and permissions are managed separately. |

The browser keeps the access token in memory. A page reload restores the session through the refresh cookie. Login rotates the CSRF secret, so the frontend requests a fresh CSRF token before refresh or logout. The original non-browser JWT endpoints also accept and return refresh tokens in JSON for existing API clients.

Import the [Postman collection](documentation/SkillNest.postman_collection.json) to try either flow. For the cookie flow, keep Postman's cookie jar enabled and use a single host throughout. Set `email`, `password`, and any registration values in a local environment. Run **Get CSRF token** before each of **Log in with cookie**, **Refresh cookie session**, and **Log out of cookie session**. Copy its `csrfToken` to the local `csrfToken` variable. Copy the login or refresh response's `access` to the local `accessToken` variable for profile requests. Keep credentials and tokens in local values and clear them when finished.

Public role selection grants access to the corresponding dashboard. Django staff, superuser, and model permissions control administration separately. For long-running deployments, run `manage.py flushexpiredtokens` periodically to remove expired token records.

## Checks

From the repository root:

```powershell
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe backend/manage.py test accounts
Invoke-RestMethod http://127.0.0.1:8000/api/health/
npm.cmd --prefix frontend run build
```

The migration check compares the models with the checked-in migrations. The test runner creates and removes a separate PostgreSQL test database and checks registration, profile ownership, CSRF, rotation, and logout. See the [PostgreSQL guide](documentation/postgresql.md) for the test role permission. The health request needs `runserver` in another terminal. The frontend build writes production assets to `frontend/dist/`.

For a browser smoke test, open `/profile` while signed out and confirm it redirects to login. Register and sign in with each account type, confirm the dashboard title, then edit a profile field and reload the page to check persistence. Log out and revisit the protected URL.

## Where to make changes

| Path | What it contains |
| --- | --- |
| `backend/config/settings.py` | Environment loading, PostgreSQL, installed apps, REST settings, and CORS |
| `backend/config/urls.py` | Admin, health, and account URL configuration |
| `backend/accounts/` | Custom user and profile models, registration and profile validation, JWT and CSRF views, migrations, and tests |
| `backend/{companies,skills,jobs,applications,freelancing,messaging,notifications,reviews}/` | Django app packages for future domain features |
| `frontend/src/main.jsx` | React entry point and routes |
| `frontend/src/{layouts,components,pages}/` | Shared application shell, listing cards, and screens |
| `frontend/src/utils/opportunities.js` | Sample jobs, projects, and skill tags |
| `frontend/src/context/AuthContext.jsx` | Current user state, session restoration, and profile updates |
| `frontend/src/services/api.js` | Axios clients, in-memory bearer token, refresh handling, and logout |
| `documentation/` | PostgreSQL instructions and a Postman collection |
