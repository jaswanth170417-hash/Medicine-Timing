import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone


class Command(BaseCommand):
    help = "Create a PostgreSQL backup in an operator-controlled private directory."

    def add_arguments(self, parser):
        parser.add_argument("--directory", type=Path, required=True)

    def handle(self, *args, directory, **options):
        if connection.vendor != "postgresql":
            raise CommandError("This command requires PostgreSQL.")
        tool = shutil.which("pg_dump")
        if not tool:
            raise CommandError("Install the PostgreSQL client tools before creating a backup.")
        directory = directory.resolve()
        served_paths = [Path(path).resolve() for path in
                        (settings.BASE_DIR, settings.MEDIA_ROOT, settings.STATIC_ROOT) if path]
        if any(directory.is_relative_to(path) for path in served_paths):
            raise CommandError("Store backups outside application, static and media directories.")
        if not directory.is_dir():
            raise CommandError("Choose an existing private backup directory.")
        config = connection.settings_dict
        env = os.environ.copy()
        postgres = {"PGHOST":"HOST", "PGPORT":"PORT", "PGUSER":"USER", "PGDATABASE":"NAME", "PGPASSWORD":"PASSWORD"}
        for key, setting in postgres.items():
            env.pop(key, None)
            if config.get(setting):
                env[key] = str(config[setting])
        for key in ("sslmode", "sslrootcert", "sslcert", "sslkey", "channel_binding"):
            env_name = {"channel_binding":"PGCHANNELBINDING"}.get(key, f"PG{key.upper()}")
            if key in config.get("OPTIONS", {}):
                env[env_name] = str(config["OPTIONS"][key])
        if "PGSSLMODE" not in env:
            env["PGSSLMODE"] = "require"
        stamp = timezone.now().strftime("%Y%m%dT%H%M%S")
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".pending-", delete=False) as scratch:
            staged = Path(scratch.name)
        try:
            result = subprocess.run(
                [tool, "--no-password", "--format=custom", "--file", str(staged)],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=900, check=False,
            )
            if result.returncode or not staged.stat().st_size:
                raise CommandError("Backup failed. Check database permissions and client compatibility.")
            completed = directory / f"medicine-timing-{stamp}-{staged.name.removeprefix('.pending-')}.dump"
            staged.replace(completed)
        except (OSError, subprocess.TimeoutExpired):
            raise CommandError("Backup could not complete. Check disk access and database connectivity.") from None
        finally:
            staged.unlink(missing_ok=True)
        self.stdout.write(self.style.SUCCESS(f"Backup created: {completed.name}"))
