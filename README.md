# SkillNest

SkillNest is a job portal and freelance marketplace with public directories for companies, jobs, and projects. Recruiters can publish jobs and review applicants. Members can save jobs and apply with a PDF resume. Both account types can post freelance projects, and members can bid on projects and deliver work through a contract. Participants can exchange private messages, receive in-app notifications, and review each other after a completed contract. Active staff can use a permission-based moderation dashboard.

## SkillNest 2.0 interface

Use the homepage to search jobs by keyword, browse freelance projects, or jump to a skill. The three public directories share a search bar and keep applied filters in the URL. On desktop the filters sit beside the results. On narrower screens, **Filters** opens a dialog with the same options. Listing cards open from any edge or with Enter, and their bookmark and management controls remain individually focusable.

The member and recruiter dashboards use live counts and show the latest events from the signed-in user's notifications. The portfolio, account, messages and staff pages use the same components. The homepage highlights the latest job and freelance project returned by their public directories.

To preview the live catalog with fictional records, use the [isolated demo setup](documentation/mca-project.md#prepare-an-isolated-demo). The seed command creates five companies, five jobs and five freelance projects with **Demo** in their names and titles.

## Setup on Windows with PowerShell

Install Python 3.13, Node.js 24 LTS, and PostgreSQL 16 or newer. Use the commands below from the SkillNest repository root. If `py -3.13` is unavailable or resolves the wrong installation, run the full path to your Python 3.13 executable in its place, for example `& 'C:\Path\To\Python313\python.exe' -m venv .venv`.

### Backend

For an existing setup, keep your current `backend/.env` and PostgreSQL database. In `backend/.env`, set `AUTH_COOKIE_SECURE=False` if you run Django in debug mode over local HTTP. Rerun `.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt` to install the required packages, then run the migration and server commands below.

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

`check` validates the Django configuration. `migrate` applies pending schema changes in place. `runserver` starts the API at http://127.0.0.1:8000. For native Django administration, use http://127.0.0.1:8000/django-admin/.

### Frontend

Open a second PowerShell window at the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open http://localhost:5173. `npm.cmd ci` installs the versions recorded in the lockfile. Vite proxies `/api/` and `/media/` to Django so the browser can load the API and company images on the frontend origin. If an existing `frontend/.env` sets an absolute `VITE_API_BASE_URL`, change it to `/api/` for this setup.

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
| `PUT /api/auth/me/avatar/` | Upload or replace your profile picture using multipart form data. |
| `DELETE /api/auth/me/avatar/` | Remove your profile picture and return to initials. |
| `GET /api/auth/avatars/{user_id}/` | View your picture or the picture of a participant in one of your conversations. |
| `PATCH /api/auth/me/` | Updates the signed-in user's first name, last name, headline, location, education, and bio with bearer authentication. Email, role, and permissions are managed separately. |

The browser keeps the access token in memory. A page reload restores the session through the refresh cookie. Login rotates the CSRF secret, so the frontend requests a fresh CSRF token before refresh or logout. The original non-browser JWT endpoints also accept and return refresh tokens in JSON for existing API clients.

Import the [Postman collection](documentation/SkillNest.postman_collection.json) to try either flow. For the cookie flow, keep Postman's cookie jar enabled and use a single host throughout. Set `email`, `password`, and any registration values in a local environment. Run **Get CSRF token** before each of **Log in with cookie**, **Refresh cookie session**, and **Log out of cookie session**. Copy its `csrfToken` to the local `csrfToken` variable. Copy the login or refresh response's `access` to the local `accessToken` variable for profile requests. Keep credentials and tokens in local values and clear them when finished.

Public role selection grants access to the corresponding dashboard. Django staff, superuser, and model permissions control administration separately. For long-running deployments, run `manage.py flushexpiredtokens` periodically to remove expired token records.

## Company management

Open **Companies** to browse public profiles. To register a company, sign in as a recruiter and open **Dashboard → Manage companies → Register company**. Use **All Companies**, **Active**, and **Archived** to switch views and see the current counts. **Archive** hides a company from the public directory. **Restore** makes it public again. **Delete permanently** is available only for archived companies, requires typing the company name, and cannot be undone. The API returns HTTP 409 while the company is active or has related records.

| Method and path | What it does |
| --- | --- |
| `GET /api/companies/` | Public directory of active companies, sorted by name. Takes `search` (name, description, industry, or location), `industry` and `location` (case-insensitive partial matches), and `page` (9 per page). |
| `GET /api/companies/{slug}/` | Public profile for an active company. |
| `GET /api/companies/mine/` | Paginated list of the signed-in recruiter's companies. Takes `status=all` (default), `active`, or `archived`. The `count` is for the filtered list and `counts` gives the recruiter's unfiltered `total`, `active`, and `archived` totals. |
| `GET /api/companies/mine/{slug}/` | Management details for a company owned by the signed-in recruiter. |
| `POST /api/companies/` | Creates a company for the signed-in recruiter. |
| `PUT` or `PATCH /api/companies/{slug}/` | Replaces or updates the active company's details. Requires its recruiter owner. |
| `DELETE /api/companies/{slug}/` | Archives the company. Requires its recruiter owner. |
| `POST /api/companies/mine/{slug}/restore/` | Restores an archived company owned by the signed-in recruiter and returns its updated details. No request body is needed. |
| `DELETE /api/companies/mine/{slug}/permanent-delete/` | Permanently removes an archived company with no dependent records. Requires its recruiter owner. Returns HTTP 204 on success. |

Company writes use the existing access token in the Authorization bearer header. Send non-blank text for `name`, `industry`, and `location` when creating a company. Optional fields are `description`, `company_size`, `founded_year`, `website`, `logo`, and `cover_image`. Company size accepts `1`, `2-10`, `11-50`, `51-200`, `201-500`, `501-1000`, or `1001+`. A founded year must have four digits and be between 1000 and the current year. Websites require a full HTTP or HTTPS URL. Existing records are preserved. If one already contains invalid required text, a founded year, or a website, correct or clear the applicable fields when editing. A staff administrator needs both **Can change company** and **Can verify company** to verify an existing company.

Use JSON for text-only writes or multipart form data for images. To clear an existing image, send its field as JSON `null` or as an empty multipart text field. Upload still JPEG, PNG, or WebP images up to 5 MB and 12 megapixels each. Django re-encodes them with Pillow and assigns filenames. In Postman, use the **Companies** folder, sign in with a recruiter account, and copy the returned slug into the local `companySlug` variable. For the dedicated multipart request, select the files on the `logo` and `cover_image` rows. Leave either row disabled to skip it.

Local uploads go to the ignored `backend/media/` directory, or the absolute directory in `DJANGO_MEDIA_ROOT`. For production, configure the web server or storage service to serve `/media/` as static image content with MIME sniffing disabled. Back up media alongside PostgreSQL. Archiving and replacing an image leave earlier uploads accessible by direct URL. After permanent deletion commits, SkillNest removes generated uploads in that company's directory that other companies do not reference. If storage cleanup fails, Django logs a warning so the files can be removed separately. Future models that reference companies should use a database foreign key with `on_delete=PROTECT` to keep related history safe across Django deletion paths.

For an existing installation, start PostgreSQL and run `.\.venv\Scripts\python.exe backend/manage.py migrate` from the repository root, then restart the backend. Migration `companies.0002_alter_company_founded_year` updates Django's validation without rewriting existing rows. Restart or rebuild the frontend to load the new management controls.

## Jobs and applications

Recruiters can open **Dashboard → Manage jobs** to create a draft under an active company they own. Add a title, description, requirements, location, work mode, employment type, and deadline. Use a comma-separated list of skills in the form. Matching skill names reuse the same record regardless of capitalization. If you disclose salary, enter both amounts, a three-letter currency code, and a salary period.

Publish a draft when it is ready. Published jobs appear on the homepage, under **Jobs**, and on their company profile through the deadline date in UTC. Closing a job stops new applications and keeps its applicant list available to the recruiter. A closed job can be published again with a valid deadline. Drafts and closed jobs can be archived. Archiving a company hides all its public jobs and pauses recruiter changes. Restoring it makes any still-eligible jobs public again.

In **Manage jobs**, choose **Archived** and select **Unarchive job** on an eligible listing. A job with prior publication or applicants returns to **Closed**. A job without either returns to **Draft**. Both statuses are private, and the existing applicants, resumes, and bookmarks remain linked. Publishing is a separate action and requires an active company and a deadline of today or later in UTC. Jobs archived by staff or hidden by moderation, including jobs at hidden companies, stay ineligible for owner restoration. Restore an archived company before unarchiving its jobs.

Members can save an open job or submit one application with an unlocked PDF resume up to 5 MB and an optional cover letter. **My applications** shows the outcome even when the job closes. A recruiter can shortlist, accept, or reject an applied candidate, or accept or reject a shortlisted candidate. A member can withdraw their own applied or shortlisted application. Accepted, rejected, and withdrawn statuses are final. A withdrawn application still counts as the member's one application for that job.

| Method and endpoint | Access and purpose |
| --- | --- |
| `GET /api/jobs/` | Public search in job title, description, requirements, company name, or skills. Filters are `company` (slug), `location`, `skill`, `work_mode`, `employment_type`, and `experience` (the candidate's years of experience). Use `page` for pagination at 9 per page. |
| `GET /api/jobs/{id}/` | Public details for an open job. A signed-in member also receives their `is_saved` flag and `application_id`. |
| `GET /api/jobs/mine/`, `GET /api/jobs/mine/{id}/` | Recruiter reads their own job records, including drafts and history. The list supports `status`, `company`, and `page`. |
| `POST /api/jobs/mine/`, `PATCH /api/jobs/mine/{id}/` | Recruiter creates a draft or edits a job under their active company. Send the company slug as `company` on creation and a JSON array of skill names as `required_skills`. |
| `POST /api/jobs/mine/{id}/status/`, `GET /api/jobs/mine/counts/` | Recruiter submits a target `status` or reads their job and application counts. Counts include `archived` and accept the optional `company` slug. |
| `POST /api/jobs/mine/{id}/restore/` | The owning recruiter sends an empty body to unarchive an eligible job. HTTP 200 returns the private management record and HTTP 409 explains an ineligible restoration. Management records expose eligibility as `can_restore`. |
| `GET /api/jobs/saved/`, `PUT /api/jobs/saved/{id}/`, `DELETE /api/jobs/saved/{id}/` | Member lists open saved jobs, saves an open job, or removes a bookmark. |
| `POST /api/applications/` | Member applies. Send multipart form data with `job`, `resume`, and optional `cover_letter`. |
| `GET /api/applications/mine/`, `GET /api/applications/mine/counts/` | Member reads their own applications or dashboard counts. The list supports `status` and `page`. |
| `POST /api/applications/{id}/withdraw/` | Member withdraws their eligible application. |
| `GET /api/applications/recruiter/{jobId}/`, `POST /api/applications/recruiter/{jobId}/{id}/status/` | Company owner lists applicants with optional `status` and `page`, or submits a review `status`. |
| `GET /api/applications/{id}/resume/` | Applicant or company owner downloads the PDF with a bearer token. The browser uses `?preview=1` to fetch a base64-encoded PDF and open it after authorization. |

Job and application writes use the same bearer access token as profile requests. In Postman, set local values for `companySlug`, `jobId`, and `applicationId` as you create records, and set `jobDeadline` to a date in `YYYY-MM-DD` format before creating the draft. Use the recruiter token to create, publish, and review. Switch to a member token to save, apply, and withdraw. On **Apply with a PDF**, select the file on the `resume` row. On **Download private resume**, save the PDF using Postman's response controls.

The new migrations in `skills`, `jobs`, and `applications` add tables and constraints. Protected foreign keys keep jobs and applications when a company is archived. A company with any jobs cannot be permanently deleted. Staff with appropriate Django admin permissions can inspect job and application history and close or archive eligible jobs. Resume access stays with the applicant and the owning recruiter.

Resume files go to the ignored `backend/private_resumes/` directory by default. In deployment, set `DJANGO_PRIVATE_RESUME_ROOT` to an absolute directory outside publicly served roots, grant access to the Django process, and back it up alongside PostgreSQL. The download endpoint checks ownership on every request and sends the file as an uncached attachment.

To upgrade an existing installation, stop Django, start PostgreSQL, and run the following from the repository root. Restart Django and Vite afterward.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend/manage.py migrate
```

## Freelance projects and contracts

Members and recruiters can post projects as individuals from **Dashboard → My Freelance Projects**. Save a draft, then open it for proposals. Open projects appear on the homepage and in the **Freelancing** directory through their proposal deadline in UTC. Owners can edit drafts and open projects. Budget and currency are fixed once a proposal arrives. Cancel an open project to reject all pending bids, or archive a draft, cancelled project, or completed project to retain its history.

Use the status filters and counts in **My Freelance Projects** to find archived listings. Choose **Restore project** and confirm. Drafts return to editing and require a separate **Open project** action to publish. Cancelled and completed projects return to their original private statuses. For older archives, a completed contract with consistent proposal history restores to **Completed**, rejected bids without a contract restore to **Cancelled**, and records without proposals or a contract restore to **Draft**. An active contract, unresolved bid or inconsistent history keeps the project archived and returns an explanation. Restoration preserves moderation flags, proposals, contracts, deliveries and reviews.

Owners can select **Reopen project** for an eligible cancelled project or **Extend deadline and reopen** for an expired open project. Confirm a proposal deadline of today or later in UTC. The deadline and status update together, and the management page switches to the **Open** tab and refreshes its counts. Reopened listings return to the public directory and existing bookmarks, and eligible members can see them in recommendations. Projects with contracts, projects hidden or cancelled by staff, and completed, in-progress, or archived projects cannot be reopened directly. A cancelled project restored from archive can be reopened in a separate action if eligible.

Members can submit one proposal per project they do not own. A bid must fit the advertised budget and include a proposed delivery duration and description. Owners can shortlist, reject, or accept a proposal, including after the proposal deadline. Accepting a proposal creates one contract, sets the project to **In progress**, and rejects other pending proposals in the same transaction.

Reopening preserves each existing proposal and its status. Rejected proposals remain rejected, and anyone who already submitted a proposal stays ineligible to bid again. Reopening leaves budget and currency unchanged.

In **My Freelance Projects**, eligible cards have a navy **Delete project** button. Type the exact project title to confirm. A project without history is permanently deleted, along with its bookmarks. Projects with proposal, completed contract, report, or audit history are removed from listings, saved results, recommendations, management lists, and project counts, and their history remains accessible to authorized users. The deletion confirmation explains which outcome applies. Cancel open projects with proposals first. Active contracts, unresolved bids, and projects hidden or cancelled by staff block deletion.

Soft-deleted listings cannot be restored or reopened. The success message links owners to the proposal history. Participants can continue to use their proposal, contract, messaging, delivery, and review pages. Staff can still review retained listing evidence and resolve existing reports.

The assigned freelancer can submit delivery notes and one to five HTTP or HTTPS links. The owner can request revisions with notes or approve the delivery to complete the contract and project. Each resubmission produces a new history entry. The contract and its work history are available to its participants. Both account types can bookmark projects, and saved lists show projects currently open for proposals.

| Method and path | What it does |
| --- | --- |
| `GET /api/projects/`, `GET /api/projects/{id}/` | Browse open projects or get a listing. The directory accepts `search`, `category`, `skill`, `currency`, `min_budget`, `max_budget`, and `page`. Budget filters match overlapping ranges and require a supported ISO 4217 currency code. |
| `GET /api/projects/currencies/` | Get the ISO 4217 codes accepted by project forms and the default for new projects and UI budget filters. |
| `GET/POST /api/projects/mine/`, `GET/PATCH /api/projects/mine/{id}/` | List owned projects, create a draft, or view and edit an owned project. The list accepts `status` and `page`. |
| `POST /api/projects/mine/{id}/status/` | Move an eligible project to `OPEN`, `CANCELLED`, or `ARCHIVED`. To open or reopen, send `{"status":"OPEN","proposal_deadline":"YYYY-MM-DD"}`. Omit the deadline to reuse a valid stored date. An expired open project needs a new deadline through this endpoint. Invalid fields return `400`, an ineligible transition returns `409`, and a non-owner gets `404`. |
| `POST /api/projects/mine/{id}/restore/` | The owner restores an archived project. Send an empty body. Returns the updated management record on success, `404` for another owner's project, and `409` for a non-archived project or unsafe history. |
| `DELETE /api/projects/mine/{id}/delete/` | The owner sends `{"title":"Exact project title","mode":"permanent"}` or uses `"soft"`, as indicated by the management record's `deletion.mode`. An unavailable action has a `deletion.reason`. Returns `200` with the applied mode, `400` for invalid confirmation, `404` for a missing project or non-owner, and `409` for a restriction or a changed deletion option. |
| `GET /api/projects/mine/counts/` | Get dashboard totals and `status_counts` for every stored status, including expired records whose stored status is `OPEN`. The existing `open_projects` total still uses the proposal deadline. |
| `POST /api/projects/{id}/proposals/`, `GET /api/projects/proposals/mine/` | A member submits a bid with `bid_amount`, `duration_days`, and `description`, or lists their proposals by `status` and `page`. |
| `GET /api/projects/mine/{id}/proposals/`, `POST /api/projects/mine/{id}/proposals/{proposalId}/status/` | The project owner lists proposals with optional `status` and `page`, or reviews one using `SHORTLISTED`, `ACCEPTED`, or `REJECTED`. |
| `GET /api/projects/saved/`, `PUT/DELETE /api/projects/saved/{id}/` | List, save, or remove the signed-in user's bookmarks. |
| `GET /api/projects/contracts/`, `GET /api/projects/contracts/{id}/` | List contracts as owner or freelancer, optionally filtering by `status` or `page`, or read one contract. |
| `GET/POST /api/projects/contracts/{id}/submissions/` | Participants read paginated work history. The assigned freelancer submits `notes` and a `delivery_links` array. |
| `POST /api/projects/contracts/{id}/submissions/{submissionId}/review/` | The owner uses `REVISION_REQUESTED` with `revision_notes`, or `APPROVED` to complete the project. |

Use the **Freelancing** folder in Postman. Set `projectDeadline` to a valid date in `YYYY-MM-DD` format. Store the returned IDs in `projectId`, `proposalId`, `contractId`, and `submissionId`. Use the owner's bearer token for posting, awards, reviews, archive, restore and reopen. Switch to a different member's token to submit a proposal and deliver work. After resubmission, update `submissionId` to the newest delivery before approving. [Postman collection](documentation/SkillNest.postman_collection.json)

To try deletion in Postman, use a disposable project, set `projectTitle` to its exact title, and select the request that matches its `deletion.mode`. Use the JSON editor to escape quotes or line breaks in a title when needed.

Projects and jobs use the same skill catalog. Django admin lists projects, proposals, contracts, work submissions, and bookmarks. Authorized staff can cancel or archive eligible projects using the same workflow rules. Restoration is available to project owners from their management page.

Phase 9.1 adds `freelancing.0003_project_archived_from_status`, a nullable column on the existing project table. Older archive records retain their data and are evaluated when the owner requests restoration. From the repository root, run the migration and then restart the local Django and Vite processes.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py showmigrations freelancing
```

For containers, use the existing Compose release procedure. The migration role owns schema changes and the current runtime grants already cover writes to the project table. [Deployment guide](documentation/deployment.md)

Phase 9.2 uses the existing project and audit tables and requires no new migration or database grants. If upgrading from before Phase 9.1, apply the existing migrations with the commands above. Restart Django and Vite to load the updated workflow.

Phase 9.3 adds `freelancing.0004_project_deleted_at`. It adds a nullable deletion timestamp and a PostgreSQL trigger that protects retained, moderated, and audited rows from permanent deletion. Apply it with the PowerShell commands above. For Compose, the release job reapplies the runtime grants including `DELETE` on `freelancing_project`. For a separate restricted PostgreSQL setup, apply `deploy/postgres/runtime-grants.sql` as the migration role after migrating. [Production database roles and release commands](documentation/deployment.md)

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
```

## Skill matching and recommendations

Members can open **Profile → Edit profile** to select up to 50 skills from the shared catalog, create a skill, or remove a selection. The same form saves experience in whole years from 0 to 80, preferred location, and preferred work mode. **Dashboard → Recommended for you** previews jobs and freelance projects and links to the paginated lists.

The score is **100 × the number of required skill IDs the member has ÷ the number of required skill IDs on the listing**. The API returns `skill_match` with `match_percentage`, `matched_skills`, and `missing_skills`. The skill arrays contain `{id, name}` objects. Jobs and projects reuse the same skill IDs. Skill names are trimmed, internal whitespace is collapsed, and case-folded names share one database key.

Recommendations include open, unexpired listings and skip ones the member owns, already applied to, or already bid on. Jobs at archived companies are excluded. PostgreSQL ranks results by the full score, newest publication or opening date, then highest listing ID. The score displayed by the API is rounded to two decimal places. Listings without required skills return a null score and appear last. Members with empty profiles still see eligible listings, with 0% on listings that specify skills.

Matching compares exact catalog IDs. It does not infer synonyms or related skills. Career preferences and years of experience are stored for the member and do not affect ranking. Compatibility reflects the current profile and listing requirements, so it can change after submission. Owners reviewing an existing application or proposal see only overlap against that listing’s required skills. Public responses and review screens do not disclose members’ other skills or career preferences.

| Method and path | What it does |
| --- | --- |
| `GET /api/skills/?search=python&page=1` | Search the shared skill catalog as a member. |
| `POST /api/skills/` | As a member, send `{"name":"Python"}`. Returns 201 for a new skill or 200 with the existing skill when the normalized name already exists. |
| `GET /api/auth/me/` | Read your profile. Member profiles include `skills`, `experience_years`, `preferred_location`, and `preferred_work_mode`. |
| `PATCH /api/auth/me/` | Set career preferences and replace the member’s selected skills with `skill_ids`, an array of catalog IDs. Omit the array to keep the current selection or send `[]` to clear it. Removing a selection leaves the shared catalog entry available. |
| `GET /api/jobs/recommended/`, `GET /api/projects/recommended/` | List ranked member recommendations, nine per page. Use `?page=2` for the next page. |
| `GET /api/jobs/{id}/`, `GET /api/projects/{id}/` | Public details include personalized compatibility when requested by an authenticated member who is not the listing owner. |
| `GET /api/applications/recruiter/{jobId}/`, `GET /api/projects/mine/{projectId}/proposals/` | Listing owners see compatibility for submitted applications or proposals. |

Example profile update after looking up or creating the skill IDs in the catalog:

```json
{
  "skill_ids": [12, 30],
  "experience_years": 4,
  "preferred_location": "Pune",
  "preferred_work_mode": "HYBRID"
}
```

Use the **Skill matching** folder in the [Postman collection](documentation/SkillNest.postman_collection.json). Set `accessToken` in your local environment to the member’s token for profile and recommendation requests. Switch to the owner’s token for review requests.

Phase 6 adds `accounts.0003_member_skill_preferences`, which adds optional profile fields and a join table to the existing skill catalog. Existing profiles retain their original data and start with no selected skills or career preferences. Apply the migration from the repository root and restart Django and Vite.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
```

## Messaging and notifications

Open an application, proposal, or contract and select **Message**. The navbar message icon opens your inbox, and the bell shows your latest notifications. Select a notification to mark it as read and open the related record. **View all notifications** opens the full history with a **Mark all as read** control.

- An application's candidate and the job's company owner can message when the application is applied, shortlisted, or accepted, its company is active, and its job has not been archived. Closing or expiring a job leaves messaging available on those applications.
- A project owner and an existing bidder can message on a submitted or shortlisted proposal while the project is open. If the proposal is accepted, its contract opens the same conversation. The two parties can continue messaging after completing the contract. Passing the proposal deadline leaves messaging available for existing eligible bidders while the project is open.
- Existing threads remain readable to their participants when the underlying application or proposal becomes ineligible. Staff status grants no additional API access. There is no directory for starting conversations with arbitrary users.

All endpoints below require the signed-in account's bearer token. Use the **Messaging and notifications** Postman folder and set `applicationId`, `proposalId`, or `contractId` to an eligible record. Copy the response ID into `conversationId`, and use a returned message or notification ID where indicated.

| Method and path | What it does |
| --- | --- |
| `GET /api/messages/conversations/?page=1` | Lists up to 20 conversations per page with the latest message, last activity, and unread count. |
| `POST /api/messages/conversations/` | Opens one thread for `{"context_type":"application","context_id":123}`. Also accepts `proposal` or `contract`. Returns 201 for a new thread and 200 for an existing eligible thread. |
| `GET /api/messages/conversations/{id}/` | Reads thread details and whether the conversation can receive messages. |
| `GET /api/messages/conversations/{id}/messages/` | Returns up to 30 messages, newest first. Follow `next` for earlier messages using an opaque cursor. |
| `POST /api/messages/conversations/{id}/messages/` | Takes `{"text":"Can we discuss the next steps?"}`. Allows up to 2,000 characters of plain text after trimming and 20 sends per account in a rolling minute. HTTP 429 includes a `Retry-After` header. |
| `POST /api/messages/conversations/{id}/read/` | Takes `{"message_id":456}` and advances your read position through that message. Retries or older IDs cannot move the position backward. |
| `GET /api/messages/unread-count/` | Counts unread incoming messages across your threads. |
| `GET /api/notifications/?page=1` | Lists up to 20 of your alerts per page, with the related record and a read timestamp. |
| `GET /api/notifications/unread-count/` | Counts your unread notifications. |
| `POST /api/notifications/{id}/read/`, `POST /api/notifications/read-all/` | Marks one notification or all of your current notifications as read. Returns HTTP 204. |

New applications and proposals notify the owner. Application decisions notify the candidate, and withdrawals notify the recruiter. Proposal status changes notify bidders, including automatic rejections when a project is awarded or cancelled. An accepted bidder gets one contract award notification. Deliveries notify the client, and revision requests and completion notify the freelancer. Every successful message notifies the other participant. The database records each event once in the same transaction as the action that created it. Reading a thread and reading its notifications are separate actions.

The frontend checks visible threads, inboxes, and unread counts every five seconds after the previous request finishes. Polling pauses in hidden tabs, stops on logout or when the corresponding screen closes, and refreshes on return. Notifications are in-app and Phase 7 starts tracking new events when deployed. Existing records can start eligible conversations without generating retroactive notifications. Messages support plain text and line breaks.

Apply the additive `messaging.0001_initial` and `notifications.0001_initial` migrations to your existing PostgreSQL database, then restart Django and rebuild or restart Vite.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
```

## Contract reviews, reports, and staff moderation

Open a completed contract to review the other participant. Each participant can leave one review with a whole-number rating from 1 to 5 and up to 2,000 characters of feedback. The contract keeps both reviews, including any a moderator hides. Open either name from the contract or **Your public reviews** from your profile to see rating summaries. Public review results include feedback, rating, date, and the author's display name and account ID.

Use **Report** on a listing, public review, or a received chat message to send a reason to staff. See the result under **Profile → Your reports**. Staff can dismiss or resolve reports with a reason. Staff with the relevant model permissions can also hide or reinstate listings and reviews. Verification, moderation, account status, report decisions, and message evidence access appear in the audit log.

Create the first superuser with `manage.py createsuperuser` if needed and assign permissions in Django admin. Sign into SkillNest with that account to open **Staff**. The dashboard shows only the sections and model statistics each account has permission to view. Use the **Security** guide when assigning privileges or reviewing how access to a reported message works. [Security and staff permissions](documentation/security.md)

| Method and path | What it does |
| --- | --- |
| `GET /api/reviews/users/{userId}/?page=1` | Reads a user's rating average and public review count and up to 20 reviews per page. Own and contract counterparts can see empty summaries. |
| `GET /api/reviews/contracts/{contractId}/` | Reads private review history and `can_review`. Requires a contract participant. |
| `POST /api/reviews/contracts/{contractId}/` | Adds a completed-contract review with `{"rating":5,"feedback":"Delivered on schedule."}`. |
| `GET /api/reports/`, `POST /api/reports/` | Lists your reports or files one with `{"target_type":"job","target_id":123,"reason":"Listing details require review."}`. Target types are `company`, `job`, `project`, `review`, and `message`. |
| `GET /api/admin/capabilities/`, `GET /api/admin/stats/` | Reads staff capabilities or authorized user, company, job, project, and contract totals. |
| `GET /api/admin/accounts/`, `PATCH /api/admin/accounts/{userId}/status/` | Searches accounts or updates an ordinary account with `active` and `reason`. |
| `GET /api/admin/content/{kind}/`, `PATCH /api/admin/content/{kind}/{id}/visibility/` | Searches companies, jobs, projects, or reviews. Toggle visibility with `hidden` and `reason`. |
| `PATCH /api/admin/companies/{id}/verification/` | Sets the company verification flag with `verified` and `reason`. |
| `GET /api/admin/reports/?status=PENDING`, `POST /api/admin/reports/{id}/resolve/` | Lists reports or records a decision with `action` (`dismiss`, `resolve`, or `hide`) and `reason`. |
| `POST /api/admin/reports/{id}/evidence/` | Audited access to the one message covered by a pending report. Requires a `reason` and the evidence permission. |
| `GET /api/admin/audit/` | Reads the paginated append-only audit history. |

Use the **Contract reviews and reports** and **Staff moderation** folders in the Postman collection. Keep a separate local `staffAccessToken` value for staff requests. Fill IDs from the API responses. The database migrations add review, report, and audit tables and append account session and listing moderation fields. Existing listings retain their visibility and completed contracts are available for reviews immediately.

From the repository root, apply the migrations, then restart Django and Vite.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
```

## Platform owner portal

Sign in through the frontend. Active accounts with both Django staff and superuser privileges land at `/admin`. The staff workspace remains available at `/staff`. To provision a new owner, use Django's interactive `createsuperuser` command.

The owner portal uses `/api/admin/platform/` for statistics, accounts, listing moderation and lifecycle actions, history, reports, announcements, and the activity log. Applications, proposals, and contracts show read-only workflow metadata. The report view reveals only the single message in a pending report and records the reason in the audit log. Project deletion uses the marketplace's active-contract, unresolved-bid, and history rules. Announcement publication controls which notices appear on the homepage.

### Advanced owner controls (11.2)

Open [Users](http://localhost:5173/admin/users) as an active staff superuser. All writes under `/api/admin/platform/` use JSON and require your own `current_password` and a nonblank `reason`. Use HTTPS outside loopback. Never store passwords in API collections. The portal throttles confirmation attempts and serializes changes in PostgreSQL. The staff workspace retains its separate, permission-limited endpoints.

- **View Profile** loads a limited professional summary from `GET accounts/{id}/profile/`. The portal excludes resumes, private conversations and profile image files.
- **Make Superadmin** and **Revoke Superadmin** call `POST accounts/{id}/manage/` with `action` set to `promote` or `revoke`. Promotion requires an active member or recruiter with a usable password. Revocation clears both staff and superuser flags and preserves the marketplace role. Review any separate groups or direct permissions in Django admin. Superuser assignment is read-only in the native editor. You cannot remove yourself or the last active owner. Changes invalidate existing sessions.
- **Deactivate** is reversible. **Retire account** disables login, discards the password and keeps the records. Ordinary activation remains blocked while the latest retirement is outstanding. **Delete Permanently** removes an eligible account and profile. Both `retire` and `delete` require the exact `email` and removal of assigned privileges first. Owned companies, business history, reports and administrative history block hard deletion. Retirement leaves listings intact, so review them separately.
- Filter companies independently by lifecycle, verification and moderation. Archive a company or job before using `POST content/{kind}/{id}/delete/` with the exact name or title in `title`. Related records and moderation can block deletion. Projects keep their own guarded deletion endpoint. Reopening via `POST content/project/{id}/lifecycle/` requires `action=reopen` and a valid `proposal_deadline`. Only eligible cancelled or expired open projects qualify. Staff cancellations remain protected until an explicit moderation release.
- Filter the activity log by `actor_id`, `action`, `target_kind`, and inclusive `start` and `end` dates (YYYY-MM-DD). Reports support `target_kind` and status. Announcements support direct publish and unpublish. Refresh before retrying a conflicting edit.

#### Restoring access and managing listings

1. In **Users**, filter by **Retired** and choose **Unretire Account**. Verify the account holder before proceeding. Type the exact email, enter a fresh password for the account twice, then supply your current owner password and a reason. Deliver the replacement password privately. There is no automatic email or forced first-login change. The account keeps its marketplace role. Earlier browser and JWT sessions remain revoked. For API clients, use `POST accounts/{id}/manage/` with `action=unretire`, `email`, `new_password`, `new_password_confirm`, `current_password` and `reason`.
2. **View Profile** lists protected dependencies by type, relationship and count. A failed permanent deletion also lists blockers. For **Delete Company**, active cards offer archiving first. Jobs, reports or moderation holds prevent permanent deletion. The recruiter dashboard still uses its existing owner-only controls.
3. **Restore Job** returns an archived job to a nonpublic status. A platform restore releases the staff archive with a new audit entry. **Reopen Job** accepts a closed job or an expired published job at an active company. Neither the job nor the company can be hidden. Use `POST content/job/{id}/lifecycle/` with `action=reopen` and `deadline` (YYYY-MM-DD, today or later). Existing applications and duplicate checks remain in place. To permanently delete a job, archive it first. Applications, reports and bookmarks block deletion.
4. **Restore Project** reconstructs a safe nonpublic status. **Release staff cancellation** is available only for a cancelled project without a visibility hold, pending report, unresolved bid or contract. Send `action=release` and the exact `title` to `POST content/project/{id}/lifecycle/`. Release neither publishes the listing nor reactivates previous bids. Reopening is a separate action. Deletion retains protected history through soft deletion, including the cancellation and release audit entries. Active contracts block deletion.

No new migration or database grants are needed for 11.2 on an existing 11.1 installation. Restart Django and rebuild the frontend together. When upgrading from before 11.1 with the restricted PostgreSQL role, run `psql -v ON_ERROR_STOP=1 -f deploy/postgres/runtime-grants.sql` from the repository root with the migration role and intended database selected. This adds DELETE on `accounts_user`, `accounts_userprofile`, and `jobs_job`. Both audit tables retain their existing access restrictions.

### Phase 11 development demo

Run these commands from the workspace root after replacing `<configured database name>` with the database selected by your Django settings.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py seed_platform_demo --confirm-database '<configured database name>'
```

The seed requires DEBUG, loopback hosts, and explicit confirmation of the configured database. It adds 20 fictional members, 5 recruiters, 15 companies, 25 jobs, 20 projects, and linked workflow history. Demo accounts have unusable passwords by default. Use `changepassword` interactively for a fictional account if you need to log in. A repeated seed leaves the tracked dataset in place.

To remove the demo from public discovery and disable its accounts, repeat the seed command with `--cleanup`. Cleanup keeps fictional contract history and refuses changes when additional participant activity is present.

## Professional profiles and demo data

Open **Profile → Edit profile** to set availability and add optional links to GitHub, LinkedIn, and a portfolio. Member profiles also show skills and career preferences. The completion meter counts the optional sections available to your account type.

In **Profile picture**, choose a JPEG, PNG, or WebP file, use the zoom and position sliders to check the crop, then select **Apply picture**. This saves the picture independently of **Save profile**. The API accepts an `image` file and optional `x` and `y` crop positions from 0 to 1 and `zoom` from 1 to 3. It accepts still images up to 5 MB and 12 megapixels and stores a 384 × 384 JPEG with metadata removed. Pictures live in the private upload directory and are visible to their owners and people with an existing conversation with them. Use bearer authentication for picture requests.

The additive `accounts.0005` migration adds the optional profile fields and a table that tracks the records created by the demo seed command. Apply it once using your normal local settings.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
```

The seed command creates five fictional companies, five jobs, and five freelance projects with searchable descriptions, shared skills, and active deadlines. The demo accounts use a password supplied through a private file. Use the isolated loopback database and media directories in the demonstration guide. [Demo setup and cleanup](documentation/mca-project.md#prepare-an-isolated-demo)

## Checks

From the repository root:

```powershell
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe backend/manage.py test accounts companies jobs applications freelancing skills messaging notifications reviews moderation config --noinput
Invoke-RestMethod http://127.0.0.1:8000/api/health/
npm.cmd --prefix frontend run build
```

The migration check compares models with migrations. The test runner creates and removes a disposable PostgreSQL test database for the full suite, including concurrent proposal acceptance and messaging, notification rollback, delivery reviews, and skill matching. See the [PostgreSQL guide](documentation/postgresql.md) for the test role permission. The health request needs `runserver` in another terminal. The frontend build writes production assets to `frontend/dist/`.

For a browser smoke test, open `/profile` while signed out and confirm it redirects to login. Register and sign in with each account type, confirm the dashboard title, then edit a profile field and reload the page to check persistence. Log out and revisit the protected URL.

With a recruiter, register a disposable company with two images and edit it from the recruiter dashboard. Find it in the public directory by industry and location. Verify the company from admin and refresh its profile to see the badge. Archive it and check that the public profile is unavailable and the **Archived** count increases. Restore it from the **Archived** tab and check that the public profile returns. Archive the disposable company again, confirm that a mismatched name keeps permanent deletion disabled, then enter the exact name. Confirm that the company disappears and all counts update. With a member, check that the directory is available and `/dashboard/companies` returns you to the member dashboard.

In a local test environment, create and publish a job as a recruiter. Find it with public search and on its company profile. Sign in as a member, save the job, and apply with a test PDF. Switch back to the recruiter, open **Applicants**, view the PDF, and shortlist or accept the application. Close the job and confirm that the member still sees their application status in **My applications**.

For the marketplace, post and open a test project, then find it on the homepage and through the directory filters. As a different member, save the project and submit a proposal. Switch to the owner, shortlist and accept the proposal, and confirm the listing becomes unavailable. Use the freelancer account to send work, the owner account to request a revision, and the freelancer account to resubmit. Approve the new delivery as the owner and check that both deliveries remain visible under **My contracts**.

For skill matching, publish a job and open a project that each require Python and React. Sign in as a member, add only Python, and save the profile. Check that each listing shows 50%, with Python matched and React missing. Apply to the job and bid on the project, then check that both leave your recommendations. Sign in as each owner and confirm the review screens show the same compatibility.

Phase 6 verification passed all 74 tests on disposable PostgreSQL 17.12, including the 64 existing tests. Django found no pending model changes. A Phase 5 to Phase 6 upgrade preserved seeded profiles, skills, jobs, projects, applications, and proposals. The Vite production build passed, and Chrome verified skill editing, recommendation pagination, and compatibility on listing and review screens, including at a 390 px viewport.

To smoke-test messaging, open the same application from the recruiter and member accounts in separate browser profiles. Send a message, verify the other account receives it within a polling cycle, and check the inbox and notification badges. Use the bell to follow the message, then mark all notifications as read. Open a proposal thread before accepting a bid and confirm the contract's **Message** button opens that thread. In a third account, try opening the thread URL and confirm it is unavailable.

Phase 7 verification passed all 87 tests on disposable PostgreSQL 17.12, including the 74 existing tests. Django's system and migration checks and the Vite production build passed. A Phase 6 to Phase 7 migration preserved seeded profiles, skills, applications, and proposals. Chrome verified both participants' chat and notification flows, contract thread reuse, outsider denial, a 390 px mobile viewport, and polling behavior during a slow request, tab visibility changes, and logout.

For Phase 8, sign in as each participant of a completed contract, submit one review per person, and open the public ratings from the contract. Report a job and a received message, then use a different staff account to hide the job and inspect the one reported message. Check the staff audit log and the original owner's private listings. Deactivate a signed-in ordinary account and confirm its browser returns to login. Reactivate the account and sign in again.

Phase 8 verification passed all 104 tests on disposable PostgreSQL, including the 87 existing tests. The Phase 7 to Phase 8 migration preserved seeded profiles, listings, applications, contracts, deliveries, messages, and alerts. Django's standard checks and the Vite production build passed. Chrome verified reviews, moderation, audited evidence, deactivation and reactivation, and the 390 px layouts. It also covered profile preferences and skill matching, company registration and restoration, job publishing and PDF applications, contract delivery and revisions, chat, and notifications. See the security guide for production check results and remaining deployment work. [Security documentation](documentation/security.md)

Phase 9 passed 108 Django tests on disposable PostgreSQL 17.12 and two backup archive tests. Checks found no pending migrations. A native Nginx HTTPS run with Django's production settings verified secure cookies, CSRF, CSP, private PDF authorization, static assets, proxy limits, and the restricted database role. Chrome verified authentication, listings, messaging, reviews, PDF preview, staff screens, and the mobile layout. A logical restore into a second database and empty file roots preserved records, audit protections, and byte-identical files and passed the same HTTPS smoke test. Vite, `pip check`, `pip-audit`, and `npm audit` passed.

Phase 9.1 passed 118 Django tests on disposable PostgreSQL 17.12 and both backup archive tests. Applying `freelancing.0003` to seeded Phase 9 records preserved archives, the moderation flag, and contract history. The restricted runtime role handled restoration with the existing grants. Django found no pending model changes. The Vite production build passed, and Chrome verified status filters and counts, archive restoration, explicit publication, and preserved contract history. The browser checks included the mobile layout at 390 px.

Phase 9.2 passed 126 Django tests on disposable PostgreSQL 17.12 and both backup archive tests. Django system and migration checks and the Vite production build passed. Chrome verified recruiter reopening, member deadline renewal at 390 px, validation feedback, moderation restrictions, refreshed totals, and restored visibility in the directory, bookmarks, and recommendations. Browser requests used the restricted runtime database role.

Phase 9.3 passed 135 Django tests on disposable PostgreSQL 17.12 and both backup archive tests. Migration `0004` preserved seeded Phase 9.2 projects and linked history. The restricted runtime role passed the grant checks and both deletion modes in Chrome. Desktop tests covered exact title confirmation, pagination, counts, restore, and reopen. Tests at 390 px covered the cancellation prerequisite, the active contract restriction, and access to retained proposals, deliveries, and reviews. The Vite production build and Django system and migration checks passed.

Phase 9.12 passed 148 Django tests on disposable PostgreSQL 17 and both backup archive tests. The accounts migration preserved an existing profile and its skill selections and career data. Django system and migration checks and the Vite production build passed. Chrome verified both portfolios, demo listing search, keyboard cropping, avatar upload and removal, chat avatars, and the 390 px layout. The reflection checks covered cursor movement, pointer leave, reduced motion, and touch fallback.

Docker Compose 5.8.1 validated the configuration and the base image tags resolved. The Windows verification host had no Docker Engine or WSL. The GitHub Actions container job provides the remaining Linux image, Gunicorn, service health, and Compose-level restore checks. [CI workflow](.github/workflows/ci.yml)

## Docker and cloud deployment

Start Docker Desktop in Linux-container mode. From PowerShell at the repository root, prepare the localhost secrets and certificate, then run the production configuration on loopback.

```powershell
.\deploy\setup-local.ps1
docker compose --env-file .env.deploy up -d --build --wait
curl.exe --cacert deploy/tls/fullchain.pem https://localhost:8443/api/ready/
docker compose --env-file .env.deploy exec app python manage.py createsuperuser
```

Open https://localhost:8443 using a trusted local certificate. The checked-in Compose template binds to loopback and keeps PostgreSQL, public media, and private resumes in separate persistent volumes. The deployment guide includes the procedure for an approved Linux host, certificate and secret permissions, release migrations, and remaining controls. [Docker and cloud guide](documentation/deployment.md)

Use the recovery guide to back up and restore PostgreSQL and both file volumes before a schema release. The architecture and demonstration guides include the ER diagram, module workflows, rule-based matching, and the isolated demo setup. [Backup and recovery](documentation/recovery.md) · [Architecture](documentation/architecture.md) · [MCA project guide](documentation/mca-project.md)

## Where to make changes

| Path | What it contains |
| --- | --- |
| `backend/config/settings.py` | Environment loading, PostgreSQL, REST settings, CORS, public image storage, and private resume storage |
| `backend/config/urls.py` | Main API, admin, and development media URLs |
| `backend/accounts/` | Custom user and profile models, registration and profile validation, JWT and CSRF views, migrations, and tests |
| `backend/companies/` | Company model, migration, directory and management API, upload validation, admin, and tests |
| `backend/skills/` | Shared skill catalog, compatibility scoring, recommendation ranking, and tests |
| `backend/jobs/` | Job lifecycle, public directory, recruiter management and saved jobs |
| `backend/applications/` | Application lifecycle, PDF validation, and private resume download |
| `backend/freelancing/` | Projects, proposals, saved projects, contract and delivery workflows, admin, migration, and tests |
| `backend/messaging/` | Context authorization, conversations, message history, per-user read positions, and tests |
| `backend/notifications/` | Transactional event creation, recipient-only alerts, read state, and tests |
| `backend/reviews/` | Contract reviews, public rating aggregates and review tests |
| `backend/moderation/` | Reports, staff permissions, moderation actions, and PostgreSQL audit protection |
| `frontend/src/main.jsx` | React entry point and routes |
| `frontend/src/{layouts,components,pages}/` | Shared application shell, listing cards, and screens |
| `frontend/src/context/AuthContext.jsx` | Current user state, session restoration, and profile updates |
| `frontend/src/services/api.js` | Axios clients, in-memory bearer token, refresh handling, and logout |
| `frontend/src/services/companies.js` | Company API calls that reuse the Axios client |
| `frontend/src/services/jobs.js` | Job and application actions that reuse the Axios client |
| `frontend/src/services/projects.js` | Project, proposal, contract, and delivery actions that reuse the Axios client |
| `frontend/src/components/{ProfileSkillsEditor,SkillMatch}.jsx` | Catalog search, skill selection, and matched and missing skill chips |
| `frontend/src/pages/RecommendationsPage.jsx` | Dashboard previews and paginated job and project recommendations |
| `frontend/src/pages/{MessagesPage,NotificationsPage}.jsx` | Inbox, conversation, and full notification history |
| `frontend/src/pages/{ReviewPages,StaffPage}.jsx` | Public reviews, personal reports, and staff dashboard |
| `frontend/src/hooks/useVisiblePolling.js` | Visibility-aware polling for active communication screens and navbar counts |
| `documentation/` | PostgreSQL instructions and a Postman collection |
