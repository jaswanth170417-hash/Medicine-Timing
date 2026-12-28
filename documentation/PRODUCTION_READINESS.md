# Production rollout gate — draft only

The branch is not a release. Never merge, deploy, run a migration on production,
rotate secrets, enable jobs or change production settings without owner approval.

## Security

This branch reconciles the previously tested security draft with the current
Android changes. Review SECURITY_ROLLOUT.md for 39-table RLS/catalog coverage,
administrator verification and Turnstile rollout, key continuity, and TLS.
RLS protects the server-managed tables from public/client roles; Django uses
a trusted server role and enforces per-record ownership. Do not grant browser
database access. Retain protected migration state during rollback.

Provision a separate high-entropy BACKUP_ENCRYPTION_KEY in the secret manager.
It must differ from the Django signing key and current/legacy report keys.
Run readiness commands with the real settings in an authorized isolated staging
environment, never export secret values. Do not rotate any existing production
key or remove legacy ciphertext access without a separately tested migration.
Provider disk encryption, storage encryption, provider backups, TLS certificate
verification, and the actual production environment remain independent checks.
Historical secret findings must be reviewed redacted, and actual exposed
credentials revoked/rotated independently; do not rewrite history without approval.

## Backup and recovery

- The admin backup and snapshot export use versioned authenticated AES-GCM
  envelopes (`.mtbackup`). Legacy stored JSON stays on disk until an approved
  migration/retention plan, but downloads are encrypted. Record CSV/XLSX exports
  are intentional privileged downloads and must be handled as sensitive data.
- The PostgreSQL operator command streams pg_dump output directly into an
  encrypted file in a private directory. It never writes a plaintext dump.
  Retain the backup key separately, and confirm backup media and private
  objects, configuration, recovery keys and off-host retention independently.
- Verify an archive: `python manage.py verify_backup /private/archive.dump.mtbackup`.
  For an authorized isolated recovery drill only, extract to a NEW file in a
  mode-0700 directory on encrypted media with `--extract-to /private/drill.dump`.
  The output is sensitive plaintext; remove it securely after the drill.
  Restore the PostgreSQL custom archive into a new disposable database using
  the matching PostgreSQL client, check fixtures/counts, ownership, encrypted
  reports and attachments, and verify RLS and TLS. Never target production.
- The admin JSON snapshot is partial (it excludes sessions, uploaded/generated
  report bytes and some logs) and is not a complete disaster recovery backup.
  Direct web restore is disabled in production. Staging fixture restores are
  guarded by password/confirmation and run atomically in memory. Legacy JSON
  remains supported for isolated recovery. Large snapshots need operator PG
  recovery; admin preflight limits JSON to 5 MB.
- Draft Linux systemd backup/monitor service and timer files are in deployment/.
  Install on a trusted always-on operator host only after approval, configure
  private path and separate key, encryption at rest and off-host copy/retention.
  Daily backup timer runs 02:30 UTC, with up to 15 minutes jitter. The monitor
  timer checks every five minutes. No live timer or provider change was made.
  These units are not an active Render cron job. Render free web services can
  sleep; use a separately approved always-on worker / operator and provider
  scheduler or other reliable external infrastructure.

## Monitoring

Anonymous GET /health/ready/ returns only ok/unavailable for database/cache.
GET /health/reminders/ additionally checks recent reminder and outbound dispatch
heartbeats, aged pending delivery, and backup heartbeat when BACKUP_DIR is set.
Configure an independent external monitor for both endpoints after deployment,
with incident notifications to an operator (no medical data). The operator
command check_operations --require-backup --alert emits a generic email to
HEALTH_CHECK_ALERT_EMAIL on failure, deduplicated for one hour when cache works,
and exits nonzero. This cannot guarantee delivery or report every provider error;
test the external alert channel, escalation and reminder runtime separately.
Health checks do not send test notifications to patients.

## Release and rollback

- The PR pipeline runs full Django tests, isolated PostgreSQL tests + encrypted
  pg_dump restoration into a disposable database, Django readiness, dependency,
  static and redacted current-tree/history secret scans. Android analysis,
  navigation/pagination tests and unsigned APK build run for relevant PRs.
  The existing one-time preview publication workflow is now manual/main-only,
  requires explicit confirmation and backend tests/scans, and cannot commit a
  website change directly to main. It was not executed; its published link is
  retained. A future production APK requires a stable signing key and a new
  separately approved release; the existing preview tag is not reused.
- After approval, make these GitHub checks required on main; disable automatic
  deploys that bypass required checks or configure Render to deploy only after CI
  passes. This is an external repository/hosting setting and has NOT been changed.
  A dependency advisory without a patched version must remain visible and block
  readiness until resolved or explicitly risk-accepted, not suppressed.
- Record last good commit/deploy ID and signed APK hash. Take and authenticate
  a complete encrypted backup; rehearse restore. Test staging migrations before
  deploying. Run `sh deployment/check-release.sh` against staged migrated data.
- For a separated migration rollout, configure MEDTIME_APPLY_MIGRATIONS=0 and
  apply approved migrations in an authorized maintenance window using the
  intended database owner. Startup uses migrate --check rather than applying
  schema changes. Preserve forward-only security migrations.
- For a bad application release, the provider rollback control can select the
  recorded last-known-good compatible deployment in one action. First confirm
  that release can operate against the migrated database (including RLS and
  encrypted formats). If incompatible, do NOT roll back schema/grants or point
  an old image at incompatible data; use a separately approved forward fix or
  isolated disaster recovery and cutover. Test the rollback in staging, then
  verify both health endpoints, login, ownership, reminder delivery, and report
  decryption. No rollback was invoked against production.

## Performance and UX

The API and long member lists use 20 records per page with stable ordering.
Flutter visible medicine/dose lists also use 20-record pages. Background sync
still retrieves the full schedule dataset to prevent missed alarms, and report
aggregation still computes the complete selected period before rendering the
page. Pagination is not a claim of network-on-demand hydration of all lists.
The login brand was resized to 264 px (2x display); photos remain compressed
and offscreen photos lazy-loaded. Loading/empty-state and compact pagination
controls were updated. Physical device, accessibility and full viewport testing
remain required before a published Android release.
