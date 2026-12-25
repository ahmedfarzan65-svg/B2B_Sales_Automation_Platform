#!/bin/sh
# Creates the schema owner and the restricted runtime role (no ownership, no BYPASSRLS).
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -v owner="$DB_OWNER_PASSWORD" -v app="$DB_APP_PASSWORD" <<'SQL'
CREATE ROLE pf_owner LOGIN NOSUPERUSER NOBYPASSRLS CREATEDB PASSWORD :'owner';
CREATE ROLE pf_app LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD :'app';
CREATE DATABASE prospectflow OWNER pf_owner;
SQL
