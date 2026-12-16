#!/bin/sh
(
    set -eu

    SKILLNEST_MIGRATOR_PASSWORD=$(cat /run/secrets/migrator_password)
    SKILLNEST_RUNTIME_PASSWORD=$(cat /run/secrets/runtime_password)
    test -n "$SKILLNEST_MIGRATOR_PASSWORD"
    test -n "$SKILLNEST_RUNTIME_PASSWORD"
    export SKILLNEST_MIGRATOR_PASSWORD SKILLNEST_RUNTIME_PASSWORD
    psql -X --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --file /opt/skillnest/roles.sql
)
