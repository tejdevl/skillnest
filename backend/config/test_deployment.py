from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.management.commands.seed_demo import require_demo_database
from accounts.models import User
from accounts.views import REFRESH_COOKIE

from .settings import required_env


class DeploymentTests(TestCase):
    def test_file_secrets_and_ambiguous_settings(self):
        with TemporaryDirectory() as directory:
            filename = Path(directory) / "key"
            secret = token_urlsafe(32)
            filename.write_text(secret + "\n", encoding="utf8")
            with patch.dict("os.environ", {"TEST_DEPLOY_SECRET_FILE": str(filename)}):
                self.assertEqual(required_env("TEST_DEPLOY_SECRET"), secret)
                with patch.dict("os.environ", {"TEST_DEPLOY_SECRET": "ambiguous"}):
                    with self.assertRaises(ImproperlyConfigured):
                        required_env("TEST_DEPLOY_SECRET")
            with patch.dict("os.environ", {"TEST_DEPLOY_SECRET_FILE": str(filename.parent / "missing")}):
                with self.assertRaises(ImproperlyConfigured):
                    required_env("TEST_DEPLOY_SECRET")

    def test_liveness_and_readiness_are_separate_and_uncached(self):
        self.assertEqual(self.client.get(reverse("health")).json(), {"status": "ok"})
        ready = self.client.get(reverse("readiness"))
        self.assertEqual(ready.json(), {"status": "ready"})
        self.assertIn("no-store", ready.headers["Cache-Control"])
        with patch("config.urls.User.objects.exists", side_effect=OperationalError("database disconnected")):
            response = self.client.get(reverse("readiness"))
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"status": "unavailable"})
            self.assertEqual(self.client.get(reverse("health")).status_code, 200)

    @override_settings(
        ALLOWED_HOSTS=["testserver"],
        AUTH_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True, SECURE_SSL_REDIRECT=True,
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"), SECURE_HSTS_SECONDS=100,
    )
    def test_https_redirect_csrf_and_secure_session_cookies(self):
        password = token_urlsafe(25)
        user = User.objects.create_user(email="https@example.test", password=password)
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.get(reverse("health")).status_code, 301)
        proxy = {"HTTP_X_FORWARDED_PROTO": "https", "HTTP_ORIGIN": "https://testserver", "HTTP_HOST": "testserver"}
        csrf = client.get(reverse("auth_csrf"), **proxy)
        self.assertTrue(csrf.cookies["csrftoken"]["secure"])
        self.assertTrue(csrf.cookies["csrftoken"]["httponly"])
        self.assertEqual(csrf.headers["Strict-Transport-Security"], "max-age=100")
        credentials = {"email": user.email, "password": password}
        self.assertEqual(client.post(reverse("token_obtain_pair"), credentials, **proxy).status_code, 403)
        login = client.post(reverse("token_obtain_pair"), credentials, HTTP_X_CSRFTOKEN=csrf.json()["csrfToken"], **proxy)
        self.assertEqual(login.status_code, 200, login.json().get("detail"))
        self.assertTrue(login.cookies[REFRESH_COOKIE]["secure"])
        self.assertTrue(login.cookies[REFRESH_COOKIE]["httponly"])
        self.assertEqual(login.cookies[REFRESH_COOKIE]["samesite"], "Lax")

    def test_demo_seed_requires_every_guard(self):
        with patch.dict("os.environ", {"SKILLNEST_ENABLE_DEMO_SEED": "1"}):
            for conditions in (
                {"DEBUG": False, "host": "127.0.0.1", "name": "skillnest_demo", "confirm": True},
                {"DEBUG": True, "host": "db", "name": "skillnest_demo", "confirm": True},
                {"DEBUG": True, "host": "127.0.0.1", "name": "skillnest", "confirm": True},
                {"DEBUG": True, "host": "127.0.0.1", "name": "skillnest_demo", "confirm": False},
            ):
                with patch("accounts.management.commands.seed_demo.settings") as settings:
                    settings.DEBUG = conditions["DEBUG"]
                    settings.ALLOWED_HOSTS = ["localhost"]
                    settings.DATABASES = {"default": {"HOST": conditions["host"], "NAME": conditions["name"]}}
                    with self.assertRaises(CommandError):
                        require_demo_database(conditions["confirm"])
