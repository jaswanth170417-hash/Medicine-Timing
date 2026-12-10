from django.db import migrations

TABLES = [
    "users","users_groups","users_user_permissions","user_profiles","user_settings","medicines","medicine_schedules",
    "medicine_reminders","medication_logs","medicine_inventory","refill_history","doctors","doctor_appointments",
    "appointment_reminders","notifications","notification_preferences","push_subscriptions","generated_reports",
    "support_tickets","audit_logs","administration_announcement","administration_jobrun",
    "django_session","django_admin_log","auth_group","auth_group_permissions","auth_permission","django_content_type",
    "django_migrations",
]

def restrict(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')")
        roles = ["PUBLIC", *(schema_editor.quote_name(name) for (name,) in cursor.fetchall())]
        for table in TABLES:
            name = schema_editor.quote_name(table)
            cursor.execute(f"REVOKE ALL ON TABLE {name} FROM {', '.join(roles)}")
            cursor.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")

class Migration(migrations.Migration):
    dependencies = [
        ("accounts","0001_initial"),("administration","0001_initial"),("appointments","0001_initial"),
        ("inventory","0001_initial"),("medicines","0001_initial"),("reminders","0001_initial"),
        ("notifications","0001_initial"),("reports","0001_initial"),("sessions","0001_initial"),
        ("admin","0003_logentry_add_action_flag_choices"),
    ]
    operations = [migrations.RunPython(restrict)]
