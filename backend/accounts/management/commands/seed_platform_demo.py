from pathlib import Path

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.platform_demo import clean_platform_dataset, seed_platform_dataset


class Command(BaseCommand):
    help = "Seed or clean up the Phase 11 fictional dataset on an explicitly selected loopback DEBUG database."

    def add_arguments(self, parser):
        parser.add_argument("--confirm-database", required=True)
        parser.add_argument("--password-file", type=Path)
        parser.add_argument("--cleanup", action="store_true")

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        loopback = {"localhost", "127.0.0.1", "::1", "[::1]"}
        if not (settings.DEBUG and database["HOST"] in loopback and set(settings.ALLOWED_HOSTS) <= loopback
                and database["NAME"] == options["confirm_database"]):
            raise CommandError("Select the exact configured loopback DEBUG database with --confirm-database.")
        if options["cleanup"]:
            self.stdout.write("Platform demo retired." if clean_platform_dataset() else "No active platform demo dataset exists.")
            return
        password = None
        if options["password_file"]:
            try:
                password = options["password_file"].read_text(encoding="utf-8").rstrip("\r\n")
                if len(password) < 16:
                    raise ValidationError("Password is too short.")
                validate_password(password)
            except (OSError, UnicodeError, ValidationError):
                raise CommandError("Supply a readable private file containing a strong password of at least 16 characters.") from None
        records = seed_platform_dataset(password)
        if records is None:
            self.stdout.write("The platform demo dataset already exists.")
            return
        for label, ids in records.items():
            if isinstance(ids, list):
                self.stdout.write(f"{label}: {len(ids)}")
