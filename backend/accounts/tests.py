from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse


@override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:5173"])
class HealthTests(SimpleTestCase):
    def test_public_health_and_local_cors(self):
        response = self.client.get(reverse("health"), HTTP_ORIGIN="http://localhost:5173")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "http://localhost:5173")

    def test_unlisted_origin_is_not_allowed(self):
        response = self.client.get(reverse("health"), HTTP_ORIGIN="https://example.com")
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)


class AccountTests(TestCase):
    def setUp(self):
        self.users = get_user_model().objects
        self.password = "Sufficient-local-test-password-943"
        self.user = self.users.create_user("Member@EXAMPLE.COM", self.password)

    def test_member_authenticates_by_email(self):
        self.assertEqual(self.user.email, "member@example.com")
        self.assertEqual(self.user.role, "MEMBER")
        self.assertFalse(self.user.is_staff)
        self.assertEqual(authenticate(email="MEMBER@example.com", password=self.password), self.user)

    def test_case_variant_is_rejected_by_database(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.users.bulk_create([self.users.model(email="MEMBER@example.com")])

    def test_superuser_uses_django_permissions(self):
        admin = self.users.create_superuser("admin@example.com", self.password)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        with self.assertRaises(ValueError):
            self.users.create_superuser("invalid@example.com", self.password, is_staff=False)

    def test_jwt_can_be_obtained_and_refreshed(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"email": "MEMBER@example.com", "password": self.password},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.json())
        refreshed = self.client.post(reverse("token_refresh"), {"refresh": response.json()["refresh"]})
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn("access", refreshed.json())
