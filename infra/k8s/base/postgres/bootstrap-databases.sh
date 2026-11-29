#!/bin/sh
set -eu

: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"
export PGPASSWORD="$POSTGRES_PASSWORD"

database_host="${PGHOST:-127.0.0.1}"

bootstrap_service_database() {
  service_db="$1"
  service_user="$2"
  service_password="$3"

  if [ -z "$service_password" ]; then
    echo "A dedicated database password is required for $service_db" >&2
    exit 1
  fi

  psql -h "$database_host" -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
    -v service_db="$service_db" -v service_user="$service_user" \
    -v service_password="$service_password" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'service_user', :'service_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'service_user')
\gexec
SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'service_user', :'service_password')
\gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'service_db', :'service_user')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'service_db')
\gexec
SELECT format('ALTER DATABASE %I OWNER TO %I', :'service_db', :'service_user')
\gexec
SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', :'service_db')
\gexec
SELECT format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO %I', :'service_db', :'service_user')
\gexec
SQL

  psql -h "$database_host" -U "$POSTGRES_USER" -d "$service_db" -v ON_ERROR_STOP=1 \
    -v admin_user="$POSTGRES_USER" -v service_user="$service_user" <<'SQL'
SELECT format('ALTER SCHEMA public OWNER TO %I', :'service_user')
\gexec
SELECT format('ALTER TABLE public.%I OWNER TO %I', tablename, :'service_user')
FROM pg_tables
WHERE schemaname = 'public' AND tableowner = :'admin_user'
\gexec
SELECT format('ALTER SEQUENCE %I.%I OWNER TO %I', namespace.nspname, relation.relname, :'service_user')
FROM pg_class AS relation
JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
WHERE namespace.nspname = 'public'
  AND relation.relkind = 'S'
  AND pg_get_userbyid(relation.relowner) = :'admin_user'
\gexec
SELECT format('ALTER VIEW public.%I OWNER TO %I', viewname, :'service_user')
FROM pg_views
WHERE schemaname = 'public' AND viewowner = :'admin_user'
\gexec
SELECT format('ALTER MATERIALIZED VIEW public.%I OWNER TO %I', matviewname, :'service_user')
FROM pg_matviews
WHERE schemaname = 'public' AND matviewowner = :'admin_user'
\gexec
SELECT format('ALTER FUNCTION %s OWNER TO %I', procedure.oid::regprocedure, :'service_user')
FROM pg_proc AS procedure
JOIN pg_namespace AS namespace ON namespace.oid = procedure.pronamespace
WHERE namespace.nspname = 'public'
  AND procedure.prokind = 'f'
  AND pg_get_userbyid(procedure.proowner) = :'admin_user'
\gexec
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
GRANT ALL PRIVILEGES ON SCHEMA public TO :"service_user";
SQL
}

bootstrap_service_database contract_db "${CONTRACT_DB_USER:-contract_app}" "${CONTRACT_DB_PASSWORD:-}"
bootstrap_service_database pricing_db "${PRICING_DB_USER:-pricing_app}" "${PRICING_DB_PASSWORD:-}"
bootstrap_service_database operation_db "${OPERATION_DB_USER:-operation_app}" "${OPERATION_DB_PASSWORD:-}"
bootstrap_service_database billing_db "${BILLING_DB_USER:-billing_app}" "${BILLING_DB_PASSWORD:-}"
bootstrap_service_database workflow_db "${WORKFLOW_DB_USER:-workflow_app}" "${WORKFLOW_DB_PASSWORD:-}"
bootstrap_service_database notification_db "${NOTIFICATION_DB_USER:-notification_app}" "${NOTIFICATION_DB_PASSWORD:-}"
bootstrap_service_database audit_db "${AUDIT_DB_USER:-audit_app}" "${AUDIT_DB_PASSWORD:-}"
bootstrap_service_database esign_db "${ESIGN_DB_USER:-esign_app}" "${ESIGN_DB_PASSWORD:-}"
