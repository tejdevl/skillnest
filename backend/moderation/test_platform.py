from secrets import token_urlsafe
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections, connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APITestCase

from accounts.models import User
from companies.models import Company
from freelancing.models import Project

from .models import Announcement, AuditLog
from .services import change_account_status


ROOT = "/api/admin/platform/"


class PlatformTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = token_urlsafe()
        cls.owner = User.objects.create_superuser(password=cls.password, email="owner@example.test")
        cls.member = User.objects.create_user(email="member@example.test")
        cls.staff = User.objects.create_user(email="staff@example.test", is_staff=True)
        cls.company = Company.objects.create(owner=cls.owner, name="Example studio", slug="example-studio")
        cls.project = Project.objects.create(
            owner=cls.owner, title="Example project", category="Design", description="Project under development.",
            budget_min=1000, budget_max=2000, proposal_deadline=timezone.localdate(), delivery_days=10,
        )

    def test_platform_routes_require_active_superuser(self):
        paths = ("stats/", "accounts/", "content/company/", "history/applications/", "history/proposals/",
                 "history/contracts/", "reports/", "audit/", "announcements/")
        for actor, status in ((None, 401), (self.member, 403), (self.staff, 403), (self.owner, 200)):
            self.client.force_authenticate(actor)
            for path in paths:
                with self.subTest(path=path, status=status):
                    self.assertEqual(self.client.get(ROOT + path).status_code, status)
        response = self.client.get("/api/auth/me/")
        self.assertIs(response.data["is_superuser"], True)
        self.assertEqual(self.client.get(ROOT + "accounts/", {"search": "member@example.test"}).data["count"], 1)
        self.assertEqual(self.client.get(ROOT + "history/messages/").status_code, 404)
        self.assertEqual(self.client.get(ROOT + "history/resumes/").status_code, 404)

    def test_owner_suspension_restore_verification_and_audit_search(self):
        self.client.force_authenticate(self.owner)
        path = f"{ROOT}accounts/{self.staff.pk}/status/"
        self.assertEqual(self.client.patch(path, {"current_password": self.password, "active": False, "reason": "Offboarding"}, format="json").status_code, 200)
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_active)
        self.assertEqual(self.staff.session_version, 1)
        self.assertEqual(self.client.patch(path, {"current_password": self.password, "active": True, "reason": "Restored"}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(f"{ROOT}accounts/{self.owner.pk}/status/",
                                          {"current_password": self.password, "active": False, "reason": "Self"}, format="json").status_code, 403)
        self.assertEqual(self.client.patch(f"{ROOT}companies/{self.company.pk}/verification/",
                                          {"current_password": self.password, "verified": True, "reason": "Manual review"}, format="json").status_code, 200)
        for action in ("archive", "restore"):
            result = self.client.post(f"{ROOT}content/company/{self.company.pk}/lifecycle/",
                                      {"current_password": self.password, "action": action, "reason": "Availability check"}, format="json")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.data["active"], action == "restore")
        self.assertEqual(self.client.get(ROOT + "audit/", {"search": "Offboarding", "target_kind": "user"}).data["count"], 1)
        self.assertEqual(self.client.get(ROOT + "audit/", {"search": "Availability check"}).data["count"], 2)

    def test_project_deletion_requires_exact_title_and_preserves_protected_records(self):
        self.client.force_authenticate(self.owner)
        path = f"{ROOT}projects/{self.project.pk}/delete/"
        self.assertEqual(self.client.post(path, {"current_password": self.password, "title": "Wrong", "reason": "Housekeeping"}, format="json").status_code, 400)
        result = self.client.post(path, {"current_password": self.password, "title": self.project.title, "reason": "Housekeeping"}, format="json")
        self.assertEqual(result.data, {"mode": "permanent"})
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action="project_deletion", target_id=self.project.pk).exists())

    def test_announcement_publication_and_privacy(self):
        self.client.force_authenticate(self.owner)
        data = {"current_password": self.password, "title": "Market update", "body": "Fictional maintenance notice.", "is_published": False,
                "reason": "Prepare a maintenance update"}
        result = self.client.post(ROOT + "announcements/", data, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(self.client.get("/api/announcements/").data, [])
        path = f"{ROOT}announcements/{result.data['id']}/"
        self.assertEqual(self.client.patch(path, {**data, "is_published": True}, format="json").status_code, 200)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/announcements/").data[0]["title"], data["title"])
        self.assertEqual(Announcement.objects.count(), 1)
        self.assertFalse(AuditLog.objects.filter(after__body__isnull=False).exists())


class ActiveOwnerConcurrencyTests(TransactionTestCase):
    def test_concurrent_owner_suspensions_leave_one_active_owner(self):
        first = User.objects.create_superuser(email="one@example.test")
        second = User.objects.create_superuser(email="two@example.test")
        barrier = Barrier(2)

        def suspend(actor, target):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                change_account_status(actor, target.pk, False, "Concurrent suspension", allow_privileged=True)
                return "suspended"
            except PermissionDenied:
                return "denied"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(suspend, first, second), pool.submit(suspend, second, first)]
            self.assertCountEqual([result.result(timeout=15) for result in results], ["suspended", "denied"])
        self.assertEqual(User.objects.filter(is_active=True, is_staff=True, is_superuser=True).count(), 1)
