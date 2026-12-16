# SkillNest security and moderation

## Authentication and permissions

| Area | Enforcement |
| --- | --- |
| API session | Django loads the current account for JWT authentication. Deactivation blocks new login and both access and refresh requests. Account status changes increment a session version for JWTs and Django admin sessions, so reactivation requires a fresh login. Pre-upgrade JWTs without a version work for accounts at version zero. |
| Browser session | Axios keeps the access token in memory. Django issues an HttpOnly, SameSite=Lax refresh cookie scoped to `/api/auth/`. HTTPS deployments use secure auth, CSRF, and Django session cookies. Browser login, refresh, and logout enforce CSRF. Refresh tokens rotate and the used token is blacklisted. Ordinary logout revokes the refresh token. An issued access token can last up to five more minutes. |
| Business objects | The APIs check object ownership or participation for company and job management, applications and resumes, proposals and contracts, messages, notifications, reviews, and reports. Write serializers choose their permitted fields explicitly. User roles, staff state, review recipients, listing visibility, and resolved report state come from the server or a restricted admin action. |
| Reports | Signed-in users can report visible listings and reviews, their own managed listings, and received messages in conversations they participate in. Each user can report a given record once. A report preserves the referenced record. Users can see their own report reason and status. |
| Moderation | Active staff need explicit Django permissions for each dashboard operation. Moderation hides a listing or review through a separate flag. Job availability also depends on company visibility. Existing applications, proposals, contracts, reviews, and messages remain accessible to authorized parties. |
| Message evidence | The standard report feed includes the report reason and message reference. A separate action requires `view_report`, `view_message_evidence`, a pending report, and a reason. It returns only the reported message, retains no copy in the audit log, and records the actor and purpose on every access. The staff dashboard has no resume or conversation browsing endpoints. |

Public review records expose feedback, rating, date, and the reviewer's account ID and display name. Active recipients with visible reviews have public rating summaries. An empty summary is available to the account holder and their contract counterparts. Moderated reviews remain in participant history and leave public rating calculations. Reviews by an inactive author are also excluded from public totals.

## Staff permission reference

Every row below also requires an active staff account. Use Django admin as a superuser to assign minimum permissions to staff accounts or groups, then use `/staff` in React for moderation.

| Operation | Django permission |
| --- | --- |
| Dashboard totals | `moderation.view_dashboard` and the corresponding `view_user`, `view_company`, `view_job`, `view_project`, or `view_contract` for each total |
| Browse accounts | `accounts.view_user` |
| Change ordinary account activation | `accounts.change_user` and `moderation.manage_account_status` |
| Browse companies, jobs, projects, or reviews | The corresponding model's `view_*` permission |
| Verify or unverify a company | `companies.change_company` and `companies.verify_company` |
| Hide or restore content | `moderation.moderate_content` and the target model's `change_*` permission |
| Browse reports | `moderation.view_report` |
| Resolve or dismiss reports | `moderation.view_report` and `moderation.change_report`. Hiding a target also requires its moderation permissions. Another moderator must decide a staff member's own report. |
| Read reported message evidence | `moderation.view_report` and `moderation.view_message_evidence` |
| Read immutable audit entries | `moderation.view_auditlog` |

React account actions apply to ordinary accounts. Staff, superusers, and accounts with group membership or direct grants are managed by trusted superusers in Django admin. Django admin restricts group writes, user creation, password changes, role changes, and staff or permission assignments to superusers. Django's job and project bulk status actions require model-change and moderation permissions and a reason. Reviews, reports, and immutable audit entries are read-only in Django admin.

Project restoration requires ownership, including when the requester is staff. The operation locks the project row and preserves its moderation flag and related records. It returns the project to a private status and rejects inconsistent history before changing the row. The existing runtime grants cover the new archive status column.

Account state changes, verification, visibility changes, bulk status actions, report decisions, and message evidence access are audited. The PostgreSQL trigger rejects UPDATE and DELETE on audit rows, including direct ORM writes. A database owner can still alter the schema or truncate tables. Use a separate migration owner in production, grant the application role only SELECT and INSERT on the audit table and the necessary sequence access, and retain backups.

## Input, uploads, and browser rendering

- Review ratings use strict JSON integers from 1 to 5 with database bounds and a unique review per contract and reviewer. Feedback, report reasons, and messages use bounded plain text. React escapes user text. External links use HTTP or HTTPS, and file previews use the existing private resume API.
- Company uploads are decoded, size- and pixel-limited, re-encoded by Pillow, and stored with generated file names. Resumes must be unlocked PDFs, are limited to 5 MB, and use a storage root outside public media. Resume downloads are participant-authorized, uncached, and sent as attachments. Set a total request body limit at the proxy and evaluate malware scanning for uploaded documents before public deployment.
- Login, registration, refresh, and report creation use application-level throttles. Messages keep the PostgreSQL-backed rolling limit per account. Django's default local-memory cache is per process, and DRF throttle updates are approximate under concurrency. Configure a trusted reverse proxy with rate limits for login, Django admin login, and uploads before public deployment. Set `DJANGO_TRUSTED_PROXY_COUNT` only for a correctly configured proxy chain. [DRF throttling documentation](https://www.django-rest-framework.org/api-guide/throttling/)
- Reviews, reports, staff lists, inboxes, and notifications are paginated. Related records are fetched with joins or batched queries. Private responses use no-store headers where sensitive data is returned, including review history, reports, staff data, messages, and resumes.

## Production checks before deployment

The Compose production configuration sets `DJANGO_DEBUG=False`, reads independent secrets from files, keeps PostgreSQL and Gunicorn on internal networks, and serves the API and frontend on the same HTTPS origin. Nginx overwrites forwarded headers, serves only generated company images under `/media/`, and applies a same-origin CSP and proxy-level upload and request limits. The app runtime has narrowly scoped database grants. Before exposing the stack, verify the final hostname, trusted proxy chain, TLS renewal, storage access, and operational rate limits. [Deployment guide](deployment.md) · [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)

`manage.py check --deploy` passed with two warnings using temporary production-like settings. HSTS already applies to the configured origin. Subdomain enforcement and preload are domain-wide decisions that still need a review of the eventual deployment and all covered subdomains.

`pip check`, Python `pip-audit`, and `npm audit` passed during Phase 9. The dependency scanners reported no known vulnerabilities. Re-run them against the release environment before hosting.
