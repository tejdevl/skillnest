import os
from pathlib import Path

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from accounts.demo import MEMBER_EMAIL, RECRUITER_EMAIL, clean_dataset, seed_dataset


LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


def require_demo_database(confirmed):
    database = settings.DATABASES["default"]
    if not (
        confirmed and settings.DEBUG and os.getenv("SKILLNEST_ENABLE_DEMO_SEED") == "1"
        and str(database["NAME"]).endswith("_demo") and database["HOST"] in LOOPBACK_HOSTS
        and set(settings.ALLOWED_HOSTS) <= LOOPBACK_HOSTS
    ):
        raise CommandError("Demo seeding requires explicit opt-in, DEBUG, loopback hosts, and a database ending in _demo.")


class Command(BaseCommand):
    help = "Seed or clean up the tracked fictional marketplace in an isolated loopback demo database."

    def add_arguments(self, parser):
        parser.add_argument("--confirm-demo", action="store_true")
        parser.add_argument("--password-file", type=Path)
        parser.add_argument("--cleanup", action="store_true")

    def handle(self, *args, **options):
        require_demo_database(options["confirm_demo"])
        if options["cleanup"]:
            removed = clean_dataset()
            self.stdout.write("Demo dataset removed." if removed else "No tracked demo dataset exists.")
            return
        if options["password_file"] is None:
            raise CommandError("Supply --password-file when creating the demo dataset.")
        try:
            password = options["password_file"].read_text(encoding="utf-8").rstrip("\r\n")
            validate_password(password)
        except (OSError, UnicodeError, ValidationError):
            raise CommandError("Supply a readable file containing a strong private demo password.") from None
        if len(password) < 16:
            raise CommandError("Use at least 16 characters for the demo password.")

        if seed_dataset(password):
            self.stdout.write(self.style.SUCCESS(f"Created five companies, five jobs and five projects. Demo accounts: {MEMBER_EMAIL}, {RECRUITER_EMAIL}."))
        else:
            self.stdout.write("The tracked demo dataset already exists.")
