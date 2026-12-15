#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username postgres --dbname sira -v app_password="$APP_PASSWORD" <<'SQL'
CREATE ROLE sira LOGIN PASSWORD :'app_password';
GRANT USAGE, CREATE ON SCHEMA public TO sira;
SQL
