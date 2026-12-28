# Production deployment

See [native Linux and systemd instructions](../documentation/MedTime.md#linux-and-systemd) for service installation and environment settings.

Review [security changes and rollout checks](../documentation/AUDIT.md) before deploying. Set REDIS_URL, explicit HTTPS origins and a random DJANGO_SECRET_KEY of at least 50 characters. Use a separate long-lived REPORT_ENCRYPTION_KEY. Keep the original key available for recovery.

## 1. Database and object storage

Create a dedicated Neon PostgreSQL database. Set DATABASE_URL to its connection URI. For a persistent Linux host, set PRIVATE_MEDIA_ROOT=/var/lib/medtime/media and give only the service account access. In Compose use /app/private-media. Leave SUPABASE_URL empty for local private storage. Use the direct endpoint on hosts with network reachability or the session pooler on IPv4-only hosts. Percent-encode special characters in the password. Set `DATABASE_URL` with `sslmode=require`. Apply migrations with the database role that owns the Django tables. Where possible, use certificate validation with the server CA and `verify-full` after confirming the production adapter preserves the requested SSL mode.

The Django migration in `core/migrations` revokes all privileges on the application tables from public, anon, and authenticated database roles, then enables row-level security without public policies. Django controls access through the session and owner-scoped ORM queries. Table ownership and any privileged PostgreSQL role must stay server-side. When adding tables, apply the same grants and RLS review.

For optional legacy object storage, create these buckets in Supabase Storage with the Public toggle off and no browser-user or anon policies:

| Bucket | Content | Suggested maximum |
| --- | --- | --- |
| `profile-photographs` | JPEG | 5 MB |
| `medicine-photographs` | JPEG | 5 MB |
| `healthcare-reports` | PDF | Choose a limit that covers your report size |

The app validates image formats and size, resizes photos, and re-encodes them as JPEG without metadata. Set `SUPABASE_URL` and `SUPABASE_STORAGE_KEY` to the project URL and backend storage credential. Keep the key in the secret store. Only HTTPS project origins under supabase.co are accepted by default. For a legitimate custom origin, set SUPABASE_STORAGE_TRUSTED_HOST independently to that exact hostname. Storage requests never follow redirects. App-mediated access checks ownership before requesting a 60-second signed URL. Signed links are bearer links for their lifetime.

## 2. Environment and reverse proxy

1. Copy `.env.example` to `.env` and set `DJANGO_DEBUG=0`.
2. Generate a strong random `DJANGO_SECRET_KEY`. Set `DJANGO_ALLOWED_HOSTS` to your domain and `DJANGO_TRUSTED_ORIGINS` to its HTTPS origin.
3. For Compose set `REDIS_URL=redis://redis:6379/0`. Redis stays on the private Compose network. For a managed Redis instance use a private authenticated connection with TLS where supported.
4. Configure SMTP sender, host, port, username, and password. Test password reset, administrator verification, and opt-in reminder email with addresses you control. Configure Turnstile site and secret keys for the exact signup hostname in the hosting secret store.
5. Generate a VAPID key pair with a trusted local VAPID tool. Set the URL-safe unpadded public key, the private PEM filename or private key accepted by pywebpush, and a `mailto:` contact in `VAPID_SUBJECT`. If you use a key file, mount it read-only in the worker and reference the in-container path.
6. Replace `example.org` in `nginx.conf`. Obtain a TLS certificate externally, place its chain and private key in `deployment/tls`, and set your renewal process to reload Nginx. Expose only Nginx. Keep the proxy header under Nginx control.
7. From the project root run `docker compose -f deployment/compose.yml up --build -d`. Run exactly one beat process. The web service applies migrations and collects static files before Gunicorn starts.
8. Run `docker compose -f deployment/compose.yml exec web python manage.py check --deploy` and `docker compose -f deployment/compose.yml exec web python manage.py createsuperuser`.

For non-container Linux deployment use the same process commands in the Compose file. Configure independent service supervision for Gunicorn, the worker, and beat. Point Nginx's static alias at the collected directory. Restrict OS-level permissions on environment files and log storage.

## 3. Admin access and operating checks

Create staff accounts using trusted deployment access and grant only the required model permissions. Support staff can receive support-ticket view/change. Operations staff can receive job-run view, which also allows aggregate operational counts. Restrict superusers to operators who manage privileged access. The admin application has no medicine or appointment record views. Production forces email verification on both administrator login routes and existing unverified staff sessions must sign in again. Before rollout, verify each staff account has a working email address and test delivery in staging. Email failures block administrator sign-in; there is no password-only fallback.

Check the worker output, error logs, and Django Admin job heartbeat after launch. Validate that a scheduled and cancelled appointment produce the expected in-app history. Verify optional browser alerts over TLS on at least one supported browser. Check that photos and saved PDFs fail to open from a second account. Use this staging smoke test before loading real records.

## 4. Recovery

Keep encrypted PostgreSQL backups and a separate copy of private object data and configuration. A PostgreSQL dump does not capture the storage object bytes. Use an approved encrypted off-host backup destination. The logical dump command and application JSON exports do not encrypt their output by themselves; ensure encrypted storage/transport and document recovery and key management. For logical backups, run `pg_dump --format=custom` against the direct or session PostgreSQL connection with ephemeral credentials. Maintain documented retention and test restoration on an isolated database and storage project. Restore database rows, their matching object keys, and service configuration together. Start the worker and beat only after the restore is checked. Define how account deletion is propagated after restoring older backups.

After an outage, review missed reminders and appointment statuses. Delivery attempts can expire during downtime. The reconciliation command can repair in-app status without waiting for beat. Monitor database, storage, and egress quotas, retention, SMTP limits, and availability of always-on worker and beat processes. Free-tier limits vary by provider and plan. A web service that sleeps cannot itself guarantee scheduled work.

- [Supabase PostgreSQL connections](https://supabase.com/docs/guides/database/connecting-to-postgres)
- [Supabase Storage buckets](https://supabase.com/docs/guides/storage/buckets/fundamentals)
- [Celery periodic tasks](https://docs.celeryq.dev/en/stable/userguide/periodic-tasks.html)


See [production readiness and rollout](../documentation/PRODUCTION_READINESS.md) for encrypted backups, monitoring, mandatory CI and staged rollback. Do not enable production jobs or change provider settings until separately approved.
