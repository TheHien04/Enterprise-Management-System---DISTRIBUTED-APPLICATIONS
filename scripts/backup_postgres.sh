#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

POSTGRES_USER="${POSTGRES_USER:-udpt}"
BACKUP_ROOT="${BACKUP_DIR:-$PROJECT_ROOT/.backups/postgres}"
QUIESCE=0

if [[ "${1:-}" == "--quiesce" ]]; then
  QUIESCE=1
elif [[ $# -gt 0 ]]; then
  printf 'Usage: %s [--quiesce]\n' "$0" >&2
  exit 2
fi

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

umask 077
mkdir -p "$BACKUP_ROOT"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
temp_dir="$BACKUP_ROOT/.incomplete-$timestamp-$$"
final_dir="$BACKUP_ROOT/$timestamp"
mkdir "$temp_dir"
cleanup() {
  if [[ -d "$temp_dir" ]]; then rm -rf -- "$temp_dir"; fi
}
trap cleanup EXIT

if (( QUIESCE )); then
  printf 'Stopping application writers for a cross-service consistent snapshot...\n'
  docker compose stop "${writers[@]}"
else
  printf 'WARNING: application writes are not paused; database archives may represent different instants.\n' >&2
  printf 'Use --quiesce for a coordinated demo snapshot; services will remain stopped afterward.\n' >&2
fi

printf 'Backing up PostgreSQL globals...\n'
docker compose exec -T postgres pg_dumpall -U "$POSTGRES_USER" --globals-only > "$temp_dir/globals.sql"

for database in "${databases[@]}"; do
  printf 'Backing up %s...\n' "$database"
  docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" --format=custom "$database" > "$temp_dir/$database.dump"
done

cat > "$temp_dir/MANIFEST.txt" <<EOF
format=udpt-postgres-backup-v1
created_utc=$timestamp
postgres_user=$POSTGRES_USER
databases=${databases[*]}
includes=PostgreSQL globals and the eight service databases
excludes=MinIO object data, Kafka records, Redis state, container images, secrets
consistency=$(if (( QUIESCE )); then printf coordinated-writers-stopped; else printf per-database-only; fi)
EOF
(cd "$temp_dir" && sha256sum globals.sql ./*.dump > SHA256SUMS)

if [[ -e "$final_dir" ]]; then
  printf 'Refusing to overwrite existing backup: %s\n' "$final_dir" >&2
  exit 1
fi
mv "$temp_dir" "$final_dir"
trap - EXIT
printf 'Backup complete: %s\n' "$final_dir"
