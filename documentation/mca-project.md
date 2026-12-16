# MCA project overview and demonstration

## Project synopsis

**Title** SkillNest, a job portal and freelance marketplace

**Problem** Job seekers and freelancers need a common place to discover suitable opportunities and track work. Recruiters and clients need a way to manage applications, proposals, and records after a decision.

**Objective** Build a role-aware web application that supports hiring and freelance work from discovery through review. Use a shared skill catalog for explainable recommendations. Keep private documents and conversations accessible only to their authorized users, with separately permissioned staff oversight.

**Implementation** React and Vite provide the responsive interface. Django REST Framework handles validation and workflow transitions over PostgreSQL. JWT access tokens remain in browser memory, and the refresh session uses secure cookies and CSRF checks over HTTPS. The deployment configuration puts Nginx and Gunicorn behind one HTTPS origin and separates database runtime, migration, and bootstrap identities.

**Matching method** Skill matching is rule-based set overlap. The API compares the member's confirmed skills with each listing's required skill IDs and reports a percentage, matched skills, and missing skills. For example, a candidate with React matches one of a listing's two requirements, React and Python, for a 50% score. Listings without required skills remain unscored. Synonyms and experience levels are outside the scoring formula.

**Scope** The project covers company management, hiring, proposals, contracts, messages, notifications, reviews, and moderation. Payments and malware scanning are outside the implemented feature set. [Architecture and ER diagram](architecture.md)

## Prepare an isolated demo

Use the ordinary Windows setup with a separate PostgreSQL database named `skillnest_demo` on loopback. Grant the demo database login access to that database using the [PostgreSQL guide](postgresql.md). Copy authorized connection details into your terminal environment rather than editing the development database settings. Keep the password file referenced below outside the repository with a private random value of at least 16 characters. Use the same process environment for both migration and the Django server.

```powershell
$env:POSTGRES_DB = 'skillnest_demo'
$env:POSTGRES_HOST = '127.0.0.1'
$env:POSTGRES_USER = '<your demo database role>'
$env:POSTGRES_PASSWORD_FILE = '<absolute path to your demo database password file>'
$env:DJANGO_DEBUG = 'True'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1'
$env:AUTH_COOKIE_SECURE = 'False'
$demoFiles = Join-Path $env:TEMP 'skillnest-mca-demo'
$env:DJANGO_MEDIA_ROOT = Join-Path $demoFiles 'media'
$env:DJANGO_PRIVATE_RESUME_ROOT = Join-Path $demoFiles 'resumes'
$env:SKILLNEST_ENABLE_DEMO_SEED = '1'
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py seed_demo --confirm-demo --password-file '<absolute path to your private demo account password file>'
.\.venv\Scripts\python.exe backend/manage.py runserver 127.0.0.1:8000
```

Use an isolated demo database and upload roots. If a PostgreSQL password is already set in the calling terminal, clear that variable before selecting `POSTGRES_PASSWORD_FILE`. The command requires DEBUG, explicit opt-in, a `_demo` database suffix, and loopback-only database and app hosts. Sign in as `avery@demo.skillnest.example` (member) or `sam@demo.skillnest.example` (recruiter and project owner) with the operator-supplied password. The five companies, five jobs, and five freelance projects carry a **Demo** label. Logos and avatars use fictional monograms. Deadlines are calculated during the first seed. Repeated runs retain existing records, deadlines, and passwords. Make a separate staff account interactively if the presentation covers administration.

To clean up a fresh demo, run this command in the same isolated environment.

```powershell
.\.venv\Scripts\python.exe backend/manage.py seed_demo --confirm-demo --cleanup
```

Cleanup uses recorded IDs to remove just the generated accounts, companies, jobs, projects, and their associated pictures. The shared skill catalog is preserved. The command stops if it finds workflow history, moderation history, or other untracked dependencies. Use a new disposable demo database for another walkthrough after creating applications, proposals, or related history.

Start Vite from a second terminal as documented in the README. Use separate browser profiles for the two participants to preserve their sessions during the walkthrough.

## Demonstration script

1. Open the public directory and sign in as the demo member. Show the professional profile and its selected skills, then open recommended jobs or projects. The Frontend Engineer job matches all three of its required skills in the seeded profile.
2. As the member, save the demo job and apply with a fictional PDF. As the recruiter, open the applicant review, view the PDF, shortlist the member, and start a conversation. Switch to the member's inbox and notification bell.
3. As the member, submit a proposal for the fictional project. As the owner, shortlist or accept the proposal and open the contract. Send a mock delivery, request a revision, and approve the revised submission. Submit one review from each account, then open the public ratings from a participant name.
4. As the owner, open **My Freelance Projects**, archive the completed project and check the **Archived** count. Restore it to **Completed** and open its contract to show the deliveries and reviews. Check that it remains absent from the public **Freelancing** directory.
5. Report a listing or a received message. Sign in as a different staff account, review the report, record a decision, and show the audit history. The message evidence action requires its own permission and reason.
6. Show the environment template, GitHub Actions workflow, and backup recovery guide. Explain the difference between a local verification run and a hosted deployment. [Deployment](deployment.md) · [Recovery](recovery.md)

## Testing summary

The PostgreSQL suite covers ownership, cookie and JWT boundaries, uploads, matching, listings, concurrent decisions, workflow transitions, review uniqueness, report privacy, and audit protection. The release checks cover migrations, Vite compilation, dependency audits, production settings, HTTPS routing, and data recovery. Consult the README for the recorded results and verification limits of this release. [Recorded checks](../README.md#checks)
