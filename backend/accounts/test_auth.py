import secrets
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User, UserProfile
from .views import REFRESH_COOKIE


class RegistrationTests(TestCase):
    def setUp(self):
        password = f" {secrets.token_urlsafe(24)} "
        self.data = {
            "first_name": "Avery",
            "last_name": "Khan",
            "email": "AVERY@example.com",
            "role": User.Role.MEMBER,
            "password": password,
            "password_confirm": password,
        }

    def register(self, **overrides):
        return self.client.post(reverse("auth_register"), {**self.data, **overrides})

    def test_registration_creates_profile_and_preserves_password_whitespace(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="avery@example.com")
        self.assertEqual(user.profile.bio, "")
        self.assertEqual(user.role, User.Role.MEMBER)
        self.assertNotIn("password", response.json())
        self.assertNotIn("password_confirm", response.json())
        credentials = {"email": self.data["email"], "password": self.data["password"]}
        self.assertEqual(self.client.post(reverse("token_obtain_pair"), credentials).status_code, 200)

    def test_public_recruiter_has_no_administrative_permissions(self):
        response = self.register(role=User.Role.RECRUITER, is_staff=True, is_superuser=True, is_active=False)
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(pk=response.json()["id"])
        self.assertEqual(user.role, User.Role.RECRUITER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_active)

    def test_invalid_role_and_email_are_rejected(self):
        response = self.register(role="ADMIN", email="invalid")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()), {"role", "email"})
        self.assertFalse(User.objects.exists())

    def test_duplicate_email_is_case_insensitive(self):
        self.assertEqual(self.register().status_code, 201)
        response = self.register(email="avery@EXAMPLE.COM")
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json())
        self.assertEqual(User.objects.count(), 1)

    def test_weak_and_mismatched_passwords_are_rejected(self):
        weak = "12345678"
        response = self.register(password=weak, password_confirm=weak)
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())
        response = self.register(password_confirm=secrets.token_urlsafe(24))
        self.assertEqual(response.status_code, 400)
        self.assertIn("password_confirm", response.json())
        self.assertFalse(User.objects.exists())


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("existing@example.com")
        self.other = User.objects.create_user("other@example.com", role=User.Role.RECRUITER)
        UserProfile.objects.create(user=self.other, headline="Recruiter profile")
        self.api = APIClient()
        self.path = reverse("auth_me")
        self.bearer = f"Bearer {RefreshToken.for_user(self.user).access_token}"

    def test_existing_account_can_read_and_start_a_profile(self):
        result = self.api.get(self.path, HTTP_AUTHORIZATION=self.bearer)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["headline"], "")
        self.assertFalse(UserProfile.objects.filter(user=self.user).exists())
        update = self.api.patch(self.path, {"first_name": "Avery"}, HTTP_AUTHORIZATION=self.bearer)
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()["first_name"], "Avery")
        self.assertEqual(update.json()["bio"], "")
        self.assertTrue(UserProfile.objects.filter(user=self.user).exists())

    def test_patch_targets_owner_and_preserves_account_permissions(self):
        update = self.api.patch(
            self.path,
            {
                "id": self.other.pk,
                "user": self.other.pk,
                "headline": "Member profile",
                "location": "Pune",
                "education": "Computer Science",
                "bio": "Available for project work.",
                "email": self.other.email,
                "role": User.Role.RECRUITER,
                "is_staff": True,
                "is_superuser": True,
            },
            HTTP_AUTHORIZATION=self.bearer,
        )
        self.assertEqual(update.status_code, 200)
        result = self.api.get(self.path, HTTP_AUTHORIZATION=self.bearer).json()
        self.assertEqual(result, update.json())
        self.assertEqual(result["id"], self.user.pk)
        self.assertEqual(result["location"], "Pune")
        self.assertEqual(result["education"], "Computer Science")
        self.assertEqual(result["bio"], "Available for project work.")
        self.assertEqual(result["email"], self.user.email)
        self.assertEqual(result["role"], User.Role.MEMBER)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)
        self.assertEqual(self.other.profile.headline, "Recruiter profile")

    def test_invalid_patch_leaves_profile_unchanged(self):
        response = self.api.patch(
            self.path, {"first_name": "Avery", "headline": "x" * 151}, HTTP_AUTHORIZATION=self.bearer
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("headline", response.json())
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "")
        self.assertFalse(UserProfile.objects.filter(user=self.user).exists())

    def test_details_require_valid_bearer_authentication(self):
        self.assertEqual(self.api.get(self.path).status_code, 401)
        self.assertEqual(self.api.patch(self.path, {"headline": "No access"}).status_code, 401)
        self.assertEqual(self.api.get(self.path, HTTP_AUTHORIZATION="Bearer invalid").status_code, 401)
        refresh = RefreshToken.for_user(self.user)
        self.assertEqual(self.api.get(self.path, HTTP_AUTHORIZATION=f"Bearer {refresh}").status_code, 401)


@override_settings(
    AUTH_COOKIE_SECURE=True,
    CSRF_COOKIE_SECURE=True,
    CSRF_TRUSTED_ORIGINS=["https://localhost:5173"],
    CORS_ALLOWED_ORIGINS=["https://localhost:5173"],
)
class BrowserAuthTests(TestCase):
    origin = "https://localhost:5173"

    def setUp(self):
        self.password = secrets.token_urlsafe(24)
        self.user = User.objects.create_user("member@example.com", self.password)
        self.api = APIClient(enforce_csrf_checks=True)

    def csrf_token(self):
        result = self.api.get(reverse("auth_csrf"), secure=True, HTTP_ORIGIN=self.origin)
        self.assertEqual(result.headers["Access-Control-Allow-Credentials"], "true")
        self.assertIn("no-store", result.headers["Cache-Control"])
        return result.json()["csrfToken"]

    def post(self, route, data=None, **headers):
        headers.setdefault("HTTP_ORIGIN", self.origin)
        return self.api.post(reverse(route), data, format="json", secure=True, **headers)

    def login(self):
        return self.post(
            "token_obtain_pair",
            {"email": self.user.email, "password": self.password},
            HTTP_X_CSRFTOKEN=self.csrf_token(),
        )

    def test_browser_login_uses_secure_cookie_and_only_bearer_auth_reads_profile(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("refresh", response.json())
        self.assertEqual(response.json()["user"]["id"], self.user.pk)
        cookie = response.cookies[REFRESH_COOKIE]
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["path"], "/api/auth/")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(self.api.get(reverse("auth_me")).status_code, 401)
        access = response.json()["access"]
        self.assertEqual(self.api.get(reverse("auth_me"), HTTP_AUTHORIZATION=f"Bearer {access}").status_code, 200)

    def test_csrf_required_for_cookie_mutations_and_origin_is_checked(self):
        self.assertEqual(self.post("token_obtain_pair").status_code, 403)
        self.assertEqual(self.post("token_obtain_pair", HTTP_ORIGIN="null").status_code, 403)
        self.assertEqual(self.post("token_obtain_pair", HTTP_SEC_FETCH_SITE="same-origin", HTTP_ORIGIN="").status_code, 403)
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.post("token_refresh").status_code, 403)
        self.assertEqual(self.post("auth_logout").status_code, 403)
        response = self.post("token_refresh", HTTP_X_CSRFTOKEN=self.csrf_token(), HTTP_ORIGIN="https://example.invalid")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_login_rotates_csrf_secret(self):
        self.csrf_token()
        old_cookie = self.api.cookies["csrftoken"].value
        self.assertEqual(self.login().status_code, 200)
        self.assertNotEqual(self.api.cookies["csrftoken"].value, old_cookie)

    def test_wrong_credentials_do_not_set_refresh_cookie(self):
        response = self.post(
            "token_obtain_pair",
            {"email": self.user.email, "password": secrets.token_urlsafe(24)},
            HTTP_X_CSRFTOKEN=self.csrf_token(),
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(REFRESH_COOKIE, response.cookies)

    def test_refresh_rotates_and_logout_revokes_current_cookie(self):
        old_refresh = self.login().cookies[REFRESH_COOKIE].value
        csrf = self.csrf_token()
        rotated = self.post("token_refresh", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(rotated.status_code, 200)
        self.assertIn("access", rotated.json())
        self.assertNotIn("refresh", rotated.json())
        self.assertEqual(rotated.json()["user_id"], self.user.pk)
        new_refresh = rotated.cookies[REFRESH_COOKIE].value
        self.assertNotEqual(old_refresh, new_refresh)
        self.api.cookies[REFRESH_COOKIE] = old_refresh
        self.assertEqual(self.post("token_refresh", HTTP_X_CSRFTOKEN=csrf).status_code, 401)

        self.api.cookies[REFRESH_COOKIE] = new_refresh
        logout = self.post("auth_logout", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(logout.status_code, 204)
        self.assertEqual(logout.cookies[REFRESH_COOKIE]["max-age"], 0)
        self.assertEqual(logout.cookies[REFRESH_COOKIE]["path"], "/api/auth/")
        self.assertEqual(self.post("auth_logout", HTTP_X_CSRFTOKEN=csrf).status_code, 204)
        self.api.cookies[REFRESH_COOKIE] = new_refresh
        self.assertEqual(self.post("token_refresh", HTTP_X_CSRFTOKEN=csrf).status_code, 401)

    def test_browser_refresh_ignores_body_tokens(self):
        refresh = str(RefreshToken.for_user(self.user))
        response = self.post("token_refresh", {"refresh": refresh}, HTTP_X_CSRFTOKEN=self.csrf_token())
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(REFRESH_COOKIE, response.cookies)

    def test_revoked_or_deleted_accounts_cannot_refresh(self):
        self.login()
        csrf = self.csrf_token()
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assertEqual(self.post("token_refresh", HTTP_X_CSRFTOKEN=csrf).status_code, 401)
        self.user.delete()
        self.assertEqual(self.post("token_refresh", HTTP_X_CSRFTOKEN=csrf).status_code, 401)

    def test_existing_body_token_can_rotate_and_log_out(self):
        refresh = RefreshToken()
        refresh[api_settings.USER_ID_CLAIM] = self.user.pk
        client = APIClient()
        refresh_path = reverse("token_refresh")
        rotated = client.post(refresh_path, {"refresh": str(refresh)}, format="json")
        self.assertEqual(rotated.status_code, 200)
        self.assertEqual(client.post(refresh_path, {"refresh": str(refresh)}, format="json").status_code, 401)
        body = {"refresh": rotated.json()["refresh"]}
        self.assertEqual(client.post(reverse("auth_logout"), body, format="json").status_code, 204)
        self.assertEqual(client.post(refresh_path, body, format="json").status_code, 401)


class ConcurrentRotationTests(TransactionTestCase):
    def test_only_one_request_can_rotate_a_token(self):
        user = User.objects.create_user("concurrent@example.com")
        refresh = str(RefreshToken.for_user(user))
        barrier = Barrier(2, timeout=10)

        def rotate():
            try:
                barrier.wait()
                return APIClient().post(reverse("token_refresh"), {"refresh": refresh}, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            statuses = list(executor.map(lambda _: rotate(), range(2)))
        self.assertCountEqual(statuses, [200, 401])
