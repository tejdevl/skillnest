# Create the local PostgreSQL database

1. Install [PostgreSQL 16 or newer for Windows](https://www.postgresql.org/download/windows/). Keep the administrator password you choose during installation.
2. Open SQL Shell (psql) from the Start menu. Connect to the `postgres` database on `localhost` as the `postgres` administrator, using port `5432` unless your installer used another port.
3. Run the following commands in psql. The `\password` command prompts twice for a new password without writing it into SQL history.

```sql
CREATE ROLE skillnest_app LOGIN;
\password skillnest_app
CREATE DATABASE skillnest OWNER skillnest_app;
```

For the full Django test suite, grant permission to create a disposable test database on this local development instance:

```sql
ALTER ROLE skillnest_app CREATEDB;
```

Set `POSTGRES_DB=skillnest`, `POSTGRES_USER=skillnest_app`, and `POSTGRES_PASSWORD` to the password you chose in `backend/.env`. Update `POSTGRES_HOST` and `POSTGRES_PORT` if your connection differs. Keep creation privileges restricted to local development or a dedicated test instance.

To verify the application login from PowerShell if psql is on PATH:

```powershell
psql -h 127.0.0.1 -p 5432 -U skillnest_app -d skillnest -W -c "SELECT current_database(), current_user;"
```

If PowerShell cannot find psql, use the SQL Shell or the full path to `psql.exe` in PostgreSQL's `bin` folder. Once you can connect, follow the [setup instructions](../README.md#backend) to apply pending migrations to your existing SkillNest database. Phase 5 adds the freelance marketplace tables and reuses the existing skill catalog. Back up the [private resume directory](../README.md#jobs-and-applications) alongside PostgreSQL.
