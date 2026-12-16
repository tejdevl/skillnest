# Backup, recovery, and rollback

A complete SkillNest snapshot includes the PostgreSQL schema and data, company images, and private resumes. Static files are rebuilt from the release. Keep a separate protected record of the release revision, image digests, configuration, and secret recovery material. Backups contain private application documents, account data, messages, and audit history. Encrypt copies at rest and in transit, restrict access, and store a verified copy off the application host.

## Create a consistent snapshot

Build the backup image and give its UID 10001 access to the directory configured by `SKILLNEST_BACKUP_DIR`. Schedule a maintenance window. Stop the edge and app and avoid release jobs, direct database edits, and upload writes until the snapshot finishes.

```sh
docker compose --env-file .env.deploy --profile ops build ops
docker compose --env-file .env.deploy stop edge app
docker compose --env-file .env.deploy run --rm --no-deps ops backup /backups/pre-release
docker compose --env-file .env.deploy up -d --wait app edge
```

Choose a new snapshot name for each run. A completed snapshot contains `database.dump`, `uploads.tar.gz`, and a SHA-256 `manifest.json`. Copy the three files together. The checksum verifies transfer integrity. Protect the manifest and backup origin through authenticated storage and access controls.

## Restore to an isolated project

Use an unused Compose project name with fresh volumes. Copy `.env.deploy` to `.env.recovery` and set `SKILLNEST_BIND_IP=127.0.0.1`, `SKILLNEST_HTTP_PORT=9080`, and `SKILLNEST_HTTPS_PORT=9443` for rehearsal. Point `SKILLNEST_BACKUP_DIR` at the backup directory. Use a certificate valid for the host you configure and the approved recovery secrets. The PostgreSQL major version must be compatible with your snapshot, and the release should match its schema or provide forward migrations.

```sh
docker compose --env-file .env.recovery -p skillnest-recovery up -d --wait db
docker compose --env-file .env.recovery -p skillnest-recovery run --rm --no-deps ops restore /backups/pre-release --confirm-empty-target
docker compose --env-file .env.recovery -p skillnest-recovery run --rm migrate
docker compose --env-file .env.recovery -p skillnest-recovery up -d --wait app edge
```

Restore verifies the backup checksums, requires empty file volumes and an empty application schema, and restores PostgreSQL in one transaction. It validates archive paths and refuses links and unsupported entries. A failure while writing files after the database commit leaves an incomplete recovery target. Investigate, then retry with fresh recovery volumes.

Compare counts and representative records for accounts, companies, jobs, applications, projects, contracts, messages, reviews, and audit history. Check both public images and authorized PDF downloads. Confirm unauthorized résumé requests fail and the runtime role lacks audit-update, deletion, and truncate privileges. Verify new writes before any traffic change. Keep the original stack and its volumes until the recovery plan is accepted.

## Roll back a release

Stop writes. Check whether the previous application version is compatible with the current schema. If compatible, rebuild or select the earlier images and start them against the existing volumes. If incompatible, restore the pre-release snapshot into a new stack using the previous application revision, verify it, then switch traffic with approval. Reconcile writes that occurred after the backup before making the restored stack authoritative. Keep both recovery checkpoints until the incident is resolved.

Before rolling back from Phase 9.3, check whether any projects have been soft-deleted. Earlier application versions ignore `deleted_at`, which can make a deleted listing visible again. Preserve the current database, use an application version that honors deletion, or reconcile deleted listings as part of restoring to a separate environment before switching traffic.

Choose backup frequency and retention based on acceptable data loss and recovery time. Rehearse restores after PostgreSQL or storage changes. Frequent or high-volume production use may call for WAL archiving and managed point-in-time recovery in addition to these offline snapshots.
