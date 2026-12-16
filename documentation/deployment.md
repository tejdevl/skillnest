# SkillNest deployment

## Prerequisites

Use a host with Docker Engine or Docker Desktop running Linux containers and the Docker Compose plugin. The images use Python 3.13, Gunicorn, Node.js 24 for the build, Nginx, and PostgreSQL 17. Reserve persistent disk for the database, uploaded company images, private resumes, and backups. Allow enough disk space to build images and retain a separate restore copy. On a server, arrange a supported Linux host, DNS, valid HTTPS certificates, and access to the upstream image and package registries before configuring traffic.

## Local HTTPS on Windows

Start Docker Desktop in Linux-container mode. From the SkillNest root in PowerShell, generate the ignored Compose configuration, random secrets, and a short-lived certificate for `localhost`. The setup script uses OpenSSL and can use Git for Windows' bundled executable.

```powershell
.\deploy\setup-local.ps1
docker compose --env-file .env.deploy config --quiet
docker compose --env-file .env.deploy up -d --build --wait
curl.exe --cacert deploy/tls/fullchain.pem https://localhost:8443/api/ready/
docker compose --env-file .env.deploy exec app python manage.py createsuperuser
```

Open https://localhost:8443. The localhost certificate is self-signed. Use a trusted development certificate or place the generated certificate in a dedicated local test trust store for browser testing. HTTP on port 8080 redirects to HTTPS. Both ports bind to loopback by default. Create the admin account interactively. The React owner portal is at `/admin` and native Django admin is at `/django-admin/`; the React staff dashboard is at `/staff`. The regular Windows Python and Vite setup remains available in the [README](../README.md).

Use `docker compose --env-file .env.deploy ps` to see service status and `docker compose --env-file .env.deploy logs migrate` to diagnose release errors. Stop the local stack with `docker compose --env-file .env.deploy stop` to keep its volumes. `/api/health/` checks whether Django responds. `/api/ready/` checks access to a core PostgreSQL table and returns HTTP 503 with a generic body when that check fails.

## Cloud server configuration

1. On the approved Linux host, install Docker Engine and Compose. Check out the exact release revision. Point the chosen domain at the host and arrange a certificate covering that hostname. Reserve ports 80 and 443 for Nginx. Restrict SSH to approved sources and leave the API and PostgreSQL on their internal Docker networks.
2. Copy `deploy/.env.example` to `.env.deploy`. Set `SKILLNEST_HOST` to the lowercase hostname covered by the certificate, ports to `80` and `443`, and `SKILLNEST_BIND_IP` to the intended interface. Leave the CORS and CSRF settings at their same-origin defaults.
3. Set `SKILLNEST_SECRET_DIR`, `SKILLNEST_TLS_DIR`, and `SKILLNEST_BACKUP_DIR` to dedicated host directories. Put four independent random values in files named `django-key`, `bootstrap-password`, `migrator-password`, and `runtime-password`. Place the TLS chain and key in `fullchain.pem` and `privkey.pem`. Keep all these directories outside the checkout on a live host, and include secrets and certificates in a protected recovery plan.
4. Grant only the required container identities read access to these files. Standard images use UID 10001 for the app, release job and backup tools, UID 101 for Nginx, and UID 999 for PostgreSQL after initialization starts. Use appropriately restricted ownership, ACLs, or a secrets provider. The database container needs the bootstrap and two role passwords on first start; the app only receives its role password and the Django key. The TLS key is needed by Nginx. Make the backup directory writable by UID 10001 and private to authorized operators.
5. Validate the Compose file, then start the stack on the authorized host. Record the source revision and built image digests. Check the public hostname over TLS, use `/api/ready/` to check PostgreSQL access, and verify the built application and authenticated workflows before admitting regular traffic.

For a standard rootful Linux Docker install with ACL support, apply the following permissions to the paths selected in step 3. For rootless Docker or user namespace remapping, translate the container IDs to their host mappings first.

```sh
secret_dir=/srv/skillnest-secrets
tls_dir=/srv/skillnest-tls
backup_dir=/srv/skillnest-backups
sudo chmod 0700 "$secret_dir" "$tls_dir" "$backup_dir"
sudo chmod 0600 "$secret_dir/"* "$tls_dir/privkey.pem" "$tls_dir/fullchain.pem"
sudo setfacl -m u:10001:r "$secret_dir/django-key" "$secret_dir/migrator-password" "$secret_dir/runtime-password"
sudo setfacl -m u:999:r "$secret_dir/bootstrap-password" "$secret_dir/migrator-password" "$secret_dir/runtime-password"
sudo setfacl -m u:101:rx "$tls_dir"
sudo setfacl -m u:101:r "$tls_dir/fullchain.pem" "$tls_dir/privkey.pem"
sudo setfacl -m u:10001:rwx "$backup_dir"
```

```sh
docker compose --env-file .env.deploy config --quiet
docker compose --env-file .env.deploy up -d --build --wait
docker compose --env-file .env.deploy exec app python manage.py createsuperuser
docker compose --env-file .env.deploy run --rm migrate python manage.py check --deploy
```

The image uses a hostname-bound HTTPS origin. If a CDN or load balancer terminates TLS in front of Nginx, update and test the upstream trust and rate-limit design before using it. The current setup treats Nginx as the only trusted forwarded-header source and overwrites those headers on each request. Configure certificate renewals to replace the mounted chain and key with the same permissions, then reload Nginx with `docker compose --env-file .env.deploy exec edge nginx -c /tmp/skillnest-nginx.conf -s reload`.

Use the default HSTS value of zero for the localhost certificate. On a live HTTPS origin, confirm renewals and redirects, then choose an appropriate `SKILLNEST_HSTS_SECONDS` value. The configuration scopes HSTS to the selected host. Consider subdomain coverage and preloading only as a separate domain-wide decision. Django's deployment check reports the resulting policy warnings. [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)

## Database roles and release process

| Identity | Scope |
| --- | --- |
| `skillnest_bootstrap` | PostgreSQL initialization and operator-only database administration. It owns the database and provisions the two login roles. |
| `skillnest_migrator` | Owns the application schema and objects. The release job runs migrations, collects Django static files, and applies the runtime grant list. The offline backup tools use this login for reading and restoring schema and data. |
| `skillnest_runtime` | Connects and uses the application schema. It receives table-by-table grants covering normal ORM workflows and sequence usage for insertable tables. It can select and append audit rows and has no audit UPDATE, DELETE, or TRUNCATE grants. |

The first-start role script runs only against an empty PostgreSQL volume. The Django app connects over the internal network. The bootstrap and migration credentials are absent from Gunicorn. The application schema and its audit trigger are maintained by the migrator. Keep that role restricted to release and recovery operators. The runtime grants file is an explicit allowlist and must be reviewed when adding models or new write operations. Use the migration role for retention commands such as `flushexpiredtokens`.

Phase 9.3 adds runtime `DELETE` on `freelancing_project`. Existing grants cover cleanup of project bookmarks and skill links. Proposal, contract, delivery, message, review, report, and audit rows keep their deletion restrictions. Foreign keys protect proposal, contract, and report history, and migration `freelancing.0004_project_deleted_at` adds a trigger protecting retained, moderated, and audited project rows. Use the release job below or reapply `deploy/postgres/runtime-grants.sql` as the migration role after running `manage.py migrate` on a non-Compose installation.

For an upgrade, record the current release and take a quiesced snapshot using the recovery guide. Stop the edge and app for schema changes. After checking out the new revision, build updated images, run the new release job, and recreate application services. Verify readiness and a representative authenticated action before ending maintenance.

```sh
docker compose --env-file .env.deploy stop edge app
# Take the snapshot described in the recovery guide before moving to the new revision.
docker compose --env-file .env.deploy build migrate app edge
docker compose --env-file .env.deploy run --rm migrate
docker compose --env-file .env.deploy up -d --wait app edge
```

The migration job is safe to rerun when the migration history is intact. If using earlier Docker images for rollback, first confirm that their code can read and write the migrated schema. For incompatible schema changes, verify a restore into a fresh project before routing users to it. [Backup and recovery](recovery.md)

## Controls and remaining deployment work

Nginx serves the built React application, collected Django static assets, and generated company images. It proxies `/api/` and `/django-admin/`. Private resumes stay on a Django-only volume and require a bearer token from an authorized participant. The proxy caps request bodies at 12 MiB, sets a same-origin CSP, replaces forwarded headers, and applies per-client limits to API, login, registration, and refresh requests. Tune the limits for actual traffic and shared networks. Keep private evidence, production secrets, and backups out of logs and public file roots.

PDF parsing checks structure, encryption, and size. A valid PDF can still contain malicious content or exercise parser flaws. Evaluate a local or private ClamAV service before accepting open public uploads. A production scanner should receive uploads in quarantine, reject or hold files when the scanner is unavailable or its signatures are stale, apply resource and time limits, and release only accepted files to the private volume. An external scanning API would need a privacy review for applicant data. The stack currently uses upload validation and access controls. Malware scanning remains an operator decision. [ClamAV scanning documentation](https://docs.clamav.net/manual/Usage/Scanning.html)
