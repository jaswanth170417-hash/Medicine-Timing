"""Verify a full dump without connecting to or modifying any database."""
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from administration.backup_crypto import decrypt_stream, POSTGRES_KIND


class Discard:
    def write(self, data):
        return len(data)


class Command(BaseCommand):
    help = "Authenticate a full PostgreSQL backup. Optionally extract to an isolated private recovery directory."

    def add_arguments(self, parser):
        parser.add_argument("backup", type=Path)
        parser.add_argument("--extract-to", type=Path, help="Explicitly extract a plaintext dump for isolated recovery only.")

    def handle(self, *args, backup, extract_to=None, **options):
        staged = None
        try:
            with backup.open("rb") as source:
                if extract_to is None:
                    decrypt_stream(source, Discard(), POSTGRES_KIND)
                else:
                    target = extract_to.resolve()
                    blocked = [Path(p).resolve() for p in (settings.BASE_DIR, settings.MEDIA_ROOT, settings.STATIC_ROOT) if p]
                    if target.exists() or any(target.is_relative_to(p) for p in blocked):
                        raise CommandError("Use a new file outside all served paths.")
                    if not target.parent.is_dir() or target.parent.stat().st_mode & 0o077:
                        raise CommandError("Use an existing private recovery directory (0700).")
                    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".recovery-", delete=False) as output:
                        staged = Path(output.name)
                        decrypt_stream(source, output, POSTGRES_KIND)
                        output.flush()
                        os.fsync(output.fileno())
                    # Never overwrite an existing recovery file (even under a race).
                    os.link(staged, target)
        except (ValueError, OSError):
            raise CommandError("Backup verification failed; no verified dump was produced.") from None
        finally:
            if staged:
                staged.unlink(missing_ok=True)
        self.stdout.write(self.style.SUCCESS("Backup authenticated successfully."))
