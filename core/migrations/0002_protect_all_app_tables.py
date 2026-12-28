"""Complete the backend-only PostgreSQL access restrictions; never relax on rollback."""
from django.db import migrations

# Frozen at this migration, including Django's internal and automatic M2M tables.
TABLES = (
    "accounts_verifiedcontact", "administration_announcement", "administration_jobrun",
    "administration_sitecontent", "administration_sitesettings", "appointment_reminders",
    "audit_logs", "auth_group", "auth_group_permissions", "auth_permission",
    "daily_visits", "database_backups", "django_admin_log", "django_content_type",
    "django_migrations", "django_session", "doctor_appointments", "doctors",
    "email_logs", "email_templates", "generated_reports", "medication_logs",
    "medicine_inventory", "medicine_reminders", "medicine_schedules", "medicines",
    "message_logs", "notification_preferences", "notifications", "push_subscriptions",
    "refill_history", "support_tickets", "ticket_replies", "uploaded_reports",
    "user_profiles", "user_settings", "users", "users_groups", "users_user_permissions",
)


def protect(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    quote = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT current_schema()")
        schema = cursor.fetchone()[0]
        cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
        roles = ", ".join(["PUBLIC", *(quote(role) for role, in cursor.fetchall())])
        for table in TABLES:
            name = f"{quote(schema)}.{quote(table)}"
            # The Django runtime is the trusted backend, not a Supabase client role.
            # Do not FORCE RLS on the owner or install permissive browser policies.
            cursor.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
            cursor.execute(f"REVOKE ALL ON TABLE {name} FROM {roles}")
            # PostgreSQL table-level revocation does not revoke column grants.
            cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
                [schema, table],
            )
            columns = ", ".join(quote(column) for column, in cursor.fetchall())
            if columns:
                cursor.execute(f"REVOKE ALL ({columns}) ON TABLE {name} FROM {roles}")


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_restrict_supabase_access"),
        ("accounts", "0004_private_contacts"),
        ("administration", "0008_announcement_announce_pub_idx_and_more"),
        ("appointments", "0003_appointment_appt_user_status_at_idx"),
        ("inventory", "0001_initial"),
        ("medicines", "0004_medicine_units_per_dose"),
        ("notifications", "0003_channelpreference_sms_and_more"),
        ("reminders", "0004_medicationlog_deducted"),
        ("reports", "0002_generatedreport_content_uploadedreport"),
    ]
    operations = [migrations.RunPython(protect)]
