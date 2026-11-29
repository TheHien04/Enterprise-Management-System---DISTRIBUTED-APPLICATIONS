#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ $# -ne 2 || "$2" != "--confirm" ]]; then
  printf 'Usage: %s <backup-directory> --confirm\n' "$0" >&2
  printf 'This replaces data in all eight service databases.\n' >&2
  exit 2
fi

backup_dir="$(cd "$1" 2>/dev/null && pwd)" || { printf 'Backup directory not found: %s\n' "$1" >&2; exit 1; }
command -v docker >/dev/null || { printf 'docker is required\n' >&2; exit 1; }
command -v sha256sum >/dev/null || { printf 'sha256sum is required\n' >&2; exit 1; }

databases=(
  contract_db pricing_db operation_db billing_db
  workflow_db notification_db audit_db esign_db
)
writers=(
  frontend api-gateway contract-service pricing-service operation-service
  billing-service workflow-service notification-service audit-service esign-service
)

[[ -f "$backup_dir/MANIFEST.txt" && -f "$backup_dir/SHA256SUMS" ]] || {
  printf 'Backup manifest or checksum file is missing\n' >&2
  exit 1
}
grep -qx 'format=udpt-postgres-backup-v1' "$backup_dir/MANIFEST.txt" || {
  printf 'Unsupported backup format\n' >&2
  exit 1
}
for database in "${databases[@]}"; do
  [[ -s "$backup_dir/$database.dump" ]] || { printf 'Missing archive for %s\n' "$database" >&2; exit 1; }
done
(cd "$backup_dir" && sha256sum --check --strict SHA256SUMS)

POSTGRES_USER="${POSTGRES_USER:-udpt}"
printf 'Stopping all application writers before replacing service databases...\n'
docker compose stop "${writers[@]}"

for database in "${databases[@]}"; do
  printf 'Replacing %s from verified archive...\n' "$database"
  docker compose exec -T postgres pg_restore \
    -U "$POSTGRES_USER" -d "$database" --single-transaction --clean --if-exists --no-owner --no-privileges \
    < "$backup_dir/$database.dump"
done

printf '\nRestore completed. Application services remain stopped.\n'
printf 'Review service health, then start the application with: docker compose up -d\n'
printf 'globals.sql is retained for reference; role changes are not applied automatically.\n'
