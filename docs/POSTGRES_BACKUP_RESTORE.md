# PostgreSQL backup and restore runbook

These scripts cover the eight service databases in the local Compose demo. They require Docker Compose v2 and `sha256sum` on the host. The backup directory contains business data: keep it access-restricted and outside public/shared folders.

## Create a backup

```sh
bash scripts/backup_postgres.sh
```

This creates a timestamped directory under `.backups/postgres` (or `BACKUP_DIR`) containing a custom-format `pg_dump` archive per service database, PostgreSQL globals, a manifest, and SHA-256 checksums. It does not overwrite an existing timestamp directory.

Without `--quiesce`, each database archive is transactionally consistent on its own, but the eight databases can represent different points in time. To pause application writers first:

```sh
bash scripts/backup_postgres.sh --quiesce
```

The frontend and application services remain stopped after this command; start them after checking the backup. `--quiesce` does not pause direct database clients or infrastructure consumers, so use maintenance mode and a broader operational plan for a production snapshot.

## Restore a backup

First make sure the PostgreSQL container is running and the selected archive is the intended recovery point. Restore replaces data in all eight service databases, so the command requires the literal `--confirm` flag:

```sh
bash scripts/restore_postgres.sh .backups/postgres/20261128T120000Z --confirm
```

The script verifies the format and checksums before stopping the application writers. Each database archive is restored in a PostgreSQL transaction, so a failed database restore rolls that database back; earlier databases in the sequence may already have completed, so keep application writers stopped and rerun the restore after resolving an error. It leaves them stopped after restoring; inspect logs and service health, then run `docker compose up -d`. It does not automatically apply `globals.sql`; restore role changes only after reviewing that SQL for the target environment.

## Recovery scope and limits

- PostgreSQL service databases and global role definitions are archived. Restore replays only the eight databases and does not replay roles.
- MinIO contract files, Kafka event/DLQ records, Redis state, configuration, and secrets are not included. Back these up separately and coordinate their recovery points with PostgreSQL before relying on a full-system recovery plan.
- The quiesced backup mode reduces cross-service write skew in the demo but is not a point-in-time recovery system. WAL archiving, encryption, off-site copies, retention, restore automation, and RPO/RTO monitoring are not configured.
- The scripts passed shell syntax validation and a control-flow simulation with a fake Docker CLI. That simulation checked archive naming, checksums, and the restore command sequence; it did not execute PostgreSQL. A real dump/restore rehearsal requires a running PostgreSQL Compose stack and is still required before operational use.
