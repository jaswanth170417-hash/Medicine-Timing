from django.db import migrations


ROLES = {
    "Admin": (
        "accounts.view_user", "accounts.change_user", "administration.view_supportticket",
        "administration.change_supportticket", "administration.delete_supportticket",
        "administration.export_supportticket", "administration.view_announcement",
        "administration.add_announcement", "administration.change_announcement",
        "administration.view_jobrun", "administration.view_auditlog",
    ),
    "Editor": (
        "administration.view_sitecontent", "administration.add_sitecontent",
        "administration.change_sitecontent", "administration.delete_sitecontent",
        "administration.view_announcement", "administration.add_announcement",
        "administration.change_announcement",
    ),
    "Manager": (
        "accounts.view_user", "administration.view_supportticket",
        "administration.view_jobrun", "administration.view_auditlog",
    ),
    "Support Staff": ("administration.view_supportticket", "administration.change_supportticket"),
}


def configure_roles(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    database = schema_editor.connection.alias
    for role, keys in ROLES.items():
        group, created = Group.objects.using(database).get_or_create(name=role)
        if not created:
            continue
        for key in keys:
            app, codename = key.split(".", 1)
            action, model = codename.split("_", 1)
            content_type, _ = ContentType.objects.using(database).get_or_create(app_label=app, model=model)
            permission, _ = Permission.objects.using(database).get_or_create(
                content_type=content_type, codename=codename,
                defaults={"name": f"Can {action} {model}"},
            )
            group.permissions.add(permission)


def protect_content_tables(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')")
        roles = ["PUBLIC", *(schema_editor.quote_name(name) for name, in cursor.fetchall())]
        for model in ("SiteContent", "SiteSettings"):
            table = schema_editor.quote_name(apps.get_model("administration", model)._meta.db_table)
            cursor.execute(f"REVOKE ALL ON TABLE {table} FROM {', '.join(roles)}")
            cursor.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


class Migration(migrations.Migration):
    dependencies = [
        ("administration", "0002_alter_supportticket_options_supportticket_is_read_and_more"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    operations = [
        migrations.RunPython(configure_roles, migrations.RunPython.noop),
        migrations.RunPython(protect_content_tables, migrations.RunPython.noop),
    ]
