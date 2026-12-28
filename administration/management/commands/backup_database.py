import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone
from administration.backup_crypto import backup_key, encrypt_stream, POSTGRES_KIND
from administration.models import JobRun


class Command(BaseCommand):
    help = "Create a PostgreSQL backup in an operator-controlled private directory."

    def add_arguments(self, parser):
        parser.add_argument("--directory", type=Path, required=True)

    def handle(self, *args, directory, **options):
        if connection.vendor != "postgresql":
            raise CommandError("This command requires PostgreSQL.")
        try:
            backup_key()
        except ValueError as exc:
            raise CommandError(str(exc)) from None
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
        staged = None
        try:
            # pg_dump streams directly through authenticated encryption. No plaintext
            # dump is ever written to the backup directory.
            with tempfile.NamedTemporaryFile(dir=directory, prefix=".pending-", delete=False) as scratch:
                staged = Path(scratch.name)
                with subprocess.Popen(
                    [tool, "--no-password", "--format=custom"],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                ) as process:
                    deadline = threading.Timer(900, process.kill)
                    deadline.start()
                    try:
                        encrypt_stream(process.stdout, scratch, POSTGRES_KIND)
                        if process.wait(timeout=10):
                            raise CommandError("Backup failed. Check database permissions and client compatibility.")
                    finally:
                        deadline.cancel()
                        if process.poll() is None:
                            process.kill()
                            process.wait()
                scratch.flush()
                os.fsync(scratch.fileno())
            completed = directory / f"medicine-timing-{stamp}-{staged.name.removeprefix('.pending-')}.dump.mtbackup"
            staged.replace(completed)
            JobRun.objects.update_or_create(job="database-backup", defaults={"last_success": timezone.now(), "last_error": ""})
        except (OSError, subprocess.TimeoutExpired, ValueError):
            raise CommandError("Backup could not complete. Check private disk access and database connectivity.") from None
        finally:
            if staged:
                staged.unlink(missing_ok=True)
        self.stdout.write(self.style.SUCCESS(f"Encrypted backup created: {completed.name}"))
