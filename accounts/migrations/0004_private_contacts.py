from django.db import migrations


def protect_contacts(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name(apps.get_model("accounts", "VerifiedContact")._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')")
        roles = ["PUBLIC", *(schema_editor.quote_name(role) for role, in cursor.fetchall())]
        cursor.execute(f"REVOKE ALL ON TABLE {table} FROM {', '.join(roles)}")
        cursor.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_verifiedcontact")]
    operations = [migrations.RunPython(protect_contacts, migrations.RunPython.noop)]
