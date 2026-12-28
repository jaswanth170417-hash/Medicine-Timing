"""Read-only readiness checks. Does not prove provider disk/backup encryption."""
from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from core.storage_security import storage_origin
from administration.backup_crypto import backup_key


def managed_tables():
    return {"django_migrations"} | {
        model._meta.db_table for model in apps.get_models(include_auto_created=True)
        if model._meta.managed and not model._meta.proxy and not model._meta.swapped
    }


def database_findings():
    if connection.vendor != "postgresql":
        return ["PostgreSQL is required to verify row-level security."]
    findings = []
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                   pg_has_role(current_user, c.relowner, 'USAGE') OR
                       (SELECT rolbypassrls OR rolsuper FROM pg_roles WHERE rolname = current_user),
                   EXISTS (SELECT 1 FROM aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a
                           WHERE a.grantee = 0),
                   EXISTS (SELECT 1 FROM pg_attribute col CROSS JOIN LATERAL aclexplode(col.attacl) a
                           WHERE col.attrelid = c.oid AND a.grantee = 0),
                   EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname IN ('anon', 'authenticated')
                       AND (has_table_privilege(r.oid, c.oid,
                               'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                            OR has_any_column_privilege(r.oid, c.oid, 'SELECT,INSERT,UPDATE,REFERENCES'))),
                   EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid)
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p')
        """)
        rows = {row[0]: row[1:] for row in cursor.fetchall()}
    tables = managed_tables()
    for table in sorted(tables):
        if table not in rows:
            findings.append(f"{table}: missing managed table")
            continue
        enabled, forced, backend, public, public_column, client, policy = rows[table]
        if not enabled or public or public_column or client or policy:
            findings.append(f"{table}: expected RLS, no browser privileges and no client policies")
        if not backend or forced:
            findings.append(f"{table}: verify Django owner/bypass access before rollout")
    # Other tables may belong to extensions or other apps. Do not alter them.
    for table in sorted(set(rows) - tables):
        if not rows[table][0]:
            findings.append(f"{table}: additional table in application schema without RLS; review ownership")
    return findings


def configuration_findings():
    findings = []
    if settings.DEBUG:
        findings.append("DEBUG is enabled.")
    if not all((settings.SECURE_SSL_REDIRECT, settings.SESSION_COOKIE_SECURE,
                settings.SESSION_COOKIE_HTTPONLY, settings.CSRF_COOKIE_SECURE,
                settings.CSRF_COOKIE_HTTPONLY, settings.SECURE_HSTS_SECONDS >= 31536000)):
        findings.append("HTTPS/cookie/HSTS settings are incomplete.")
    if settings.SESSION_COOKIE_SAMESITE != "Lax" or settings.CSRF_COOKIE_SAMESITE != "Lax":
        findings.append("Unexpected cookie SameSite configuration.")
    if (len(settings.REPORT_ENCRYPTION_KEY) < 32
            or settings.REPORT_ENCRYPTION_KEY == settings.SECRET_KEY):
        findings.append("An independent report encryption key is required.")
    try:
        backup_key()
    except ValueError:
        findings.append("An independent backup encryption key is required.")
    if not (settings.SIGNUP_BOT_PROTECTION and settings.TURNSTILE_SITE_KEY
            and settings.TURNSTILE_SECRET_KEY):
        findings.append("Production signup challenge keys are required.")
    if settings.DATABASES["default"].get("OPTIONS", {}).get("sslmode") not in {
        "require", "verify-ca", "verify-full"
    }:
        findings.append("Database TLS mode is not configured.")
    if not settings.ADMIN_MFA_REQUIRED:
        findings.append("Production administrator verification must be mandatory.")
    if settings.SUPABASE_URL:
        try:
            storage_origin(settings.SUPABASE_URL, settings.SUPABASE_STORAGE_TRUSTED_HOST)
        except ValueError:
            findings.append("Private storage requires a trusted HTTPS origin.")
        if not settings.SUPABASE_STORAGE_KEY:
            findings.append("Private storage credential is missing.")
    if settings.SMTP_HOST and settings.SMTP_SECURITY == "none" and not settings.RESEND_API_KEY:
        findings.append("SMTP transport is configured without TLS.")
    return findings


class Command(BaseCommand):
    help = "Read-only check of production security configuration and PostgreSQL RLS."

    def add_arguments(self, parser):
        parser.add_argument("--configuration-only", action="store_true", help="Do not connect to the database.")
        parser.add_argument("--database-only", action="store_true", help="Check only table protection.")

    def handle(self, *args, **options):
        if options["configuration_only"] and options["database_only"]:
            raise CommandError("Choose at most one check scope.")
        findings = [] if options["database_only"] else configuration_findings()
        if not options["configuration_only"]:
            findings += database_findings()
        for item in findings:
            self.stderr.write(item)
        self.stdout.write("Provider disk, storage and backup encryption require independent evidence.")
        if findings:
            raise CommandError("Security readiness checks failed.")
        self.stdout.write(self.style.SUCCESS("Selected security checks passed."))
