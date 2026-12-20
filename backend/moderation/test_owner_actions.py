from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from secrets import token_urlsafe
from threading import Barrier

from django.core.cache import cache
from django.db import connections
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import User, UserProfile
from accounts.serializers import LoginSerializer
from applications.models import Application
from companies.models import Company
from freelancing.models import Contract, Project, Proposal
from jobs.models import Job
from .models import AuditLog, Report

ROOT = "/api/admin/platform/"
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=FAST)
class ManagementTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.password = token_urlsafe()
        self.owner = User.objects.create_superuser("owner@example.test", self.password)
        self.client.force_authenticate(self.owner)
        self.target = User.objects.create_user("target@example.test", token_urlsafe(), role="RECRUITER")
        self.path = f"accounts/{self.target.pk}/manage/"

    def post(self, path, **data):
        return self.client.post(ROOT + path, {"current_password": self.password, "reason": "Test approval", **data}, format="json")

    def test_access_and_confirmation(self):
        for user in (self.target, User.objects.create_user("staff@example.test", is_staff=True)):
            self.client.force_authenticate(user)
            self.assertEqual(self.post(self.path, action="promote").status_code, 403)
            self.assertEqual(self.client.get(ROOT + self.path.replace("manage", "profile")).status_code, 403)
        self.client.force_authenticate(self.owner)
        for password in (None, token_urlsafe()):
            self.assertEqual(self.post(self.path, action="promote", current_password=password).status_code, 403)
        for action in ("revoke", "delete", "retire"):
            self.assertEqual(self.post(f"accounts/{self.owner.pk}/manage/", action=action).status_code, 403)
        self.assertEqual(self.post(self.path, action="promote", is_staff=True).status_code, 400)
        self.assertFalse(AuditLog.objects.exists())

    def test_role_preservation_and_token_revocation(self):
        for role in User.Role.values:
            self.target.role = role
            self.target.save()
            for action in ("promote", "revoke"):
                token = LoginSerializer.get_token(self.target)
                self.assertEqual(self.post(self.path, action=action).status_code, 200)
                self.target.refresh_from_db()
                self.assertEqual(self.target.is_superuser, action == "promote")
                self.assertEqual(self.target.is_staff, action == "promote")
                self.assertEqual(self.target.role, role)
                self.assertEqual(APIClient().get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token.access_token}").status_code, 401)
        self.assertEqual(self.client.get(ROOT + "audit/", {"actor_id": self.owner.pk, "action": "account_permissions",
                         "start": timezone.localdate(), "end": timezone.localdate()}).data["count"], 4)

    def test_native_password_reset_requires_confirmation_and_revokes_sessions(self):
        self.client.force_login(self.owner)
        path = reverse("admin:auth_user_password_change", args=[self.target.pk])
        self.assertContains(self.client.get(path), "current_password")
        password = token_urlsafe()
        data = {"password1": password, "password2": password, "usable_password": "true"}
        self.assertEqual(self.client.post(path, data).status_code, 403)
        self.assertEqual(self.client.post(path, {**data, "current_password": self.password}).status_code, 302)
        self.target.refresh_from_db()
        self.assertTrue(self.target.check_password(password))
        self.assertEqual(self.target.session_version, 1)

    def test_stale_announcement_update(self):
        values = {"title": "News", "body": "Scheduled maintenance", "is_published": False}
        result = self.post("announcements/", **values)
        self.assertEqual(result.status_code, 201)
        path = ROOT + f"announcements/{result.data['id']}/"
        values.update(current_password=self.password, reason="Publish", expected_update=result.data["updated_at"],
                      is_published=True)
        self.assertEqual(self.client.patch(path, values, format="json").status_code, 200)
        self.assertEqual(self.client.patch(path, values, format="json").status_code, 409)

    def test_delete_and_profile(self):
        UserProfile.objects.create(user=self.target, headline="Designer")
        profile = self.client.get(ROOT + self.path.replace("manage", "profile")).data
        self.assertEqual(profile["Headline"], "Designer")
        self.assertNotIn("password", profile)
        for email in ("", self.target.email.upper()):
            self.assertEqual(self.post(self.path, action="delete", email=email).status_code, 400)
        self.assertEqual(self.post(self.path, action="delete", email=self.target.email, reason=" ").status_code, 400)
        self.assertEqual(self.post(self.path, action="delete", email=self.target.email).status_code, 200)
        self.assertFalse(User.objects.filter(pk=self.target.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action="account_deletion").exists())

    def test_retire_preserves_company(self):
        company = Company.objects.create(owner=self.target, name="Protected")
        self.assertEqual(self.post(self.path, action="delete", email=self.target.email).status_code, 409)
        self.assertTrue(Company.objects.filter(pk=company.pk).exists())
        self.assertEqual(self.post(self.path, action="retire", email=self.target.email).status_code, 200)
        self.target.refresh_from_db()
        self.assertFalse(self.target.is_active or self.target.has_usable_password())
        self.assertEqual(self.client.patch(ROOT + self.path.replace("manage", "status"), {
            "current_password": self.password, "active": True, "reason": "Try activation"}, format="json").status_code, 409)

    def test_unretire_requires_owner_and_fresh_credentials(self):
        replacement = token_urlsafe()
        values = dict(action="unretire", email=self.target.email, new_password=replacement,
                      new_password_confirm=replacement)
        self.assertEqual(self.post(self.path, **values).status_code, 409)
        token = LoginSerializer.get_token(self.target)
        self.assertEqual(self.post(self.path, action="retire", email=self.target.email).status_code, 200)
        self.assertEqual(self.client.get(ROOT + "accounts/?retired=true").data["count"], 1)
        self.client.force_authenticate(User.objects.create_user("staff@example.test", is_staff=True))
        self.assertEqual(self.post(self.path, **values).status_code, 403)
        self.client.force_authenticate(self.owner)
        for invalid, status in [({"current_password": token_urlsafe()}, 403), ({"reason": " "}, 400),
                                ({"new_password_confirm": token_urlsafe()}, 400), ({"email": "wrong"}, 400),
                                ({"new_password": "a", "new_password_confirm": "a"}, 400)]:
            self.assertEqual(self.post(self.path, **{**values, **invalid}).status_code, status)
        self.assertEqual(self.post(self.path, **values).status_code, 200)
        self.target.refresh_from_db()
        self.assertTrue(self.target.is_active and self.target.check_password(replacement))
        self.assertEqual(self.target.session_version, 2)
        self.assertFalse(self.target.is_superuser or self.target.is_staff)
        self.assertEqual(self.client.get(ROOT + "accounts/?retired=true").data["count"], 0)
        self.assertEqual(APIClient().get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token.access_token}").status_code, 401)
        self.assertEqual(APIClient().post("/api/auth/token/refresh/", {"refresh": str(token)}, format="json").status_code, 401)
        self.assertEqual(AuditLog.objects.filter(action="account_unretired").count(), 1)
        self.assertNotIn(replacement, str(self.client.get(ROOT + "audit/").data))
        self.assertEqual(self.post(self.path, action="retire", email=self.target.email).status_code, 200)
        self.assertTrue(AuditLog.retirement(self.target.pk).exists())

    def test_dependency_breakdown_and_archive(self):
        company = Company.objects.create(owner=self.target, name="Studio")
        job = Job.objects.create(company=company, title="Analyst", deadline=timezone.localdate())
        Application.objects.create(job=job, applicant=self.target, resume="secret.pdf")
        detail = self.post(self.path, action="delete", email=self.target.email).data["detail"]
        self.assertIn("companies (owner): 1", detail)
        self.assertIn("applications (applicant): 1", detail)
        self.assertNotIn("secret.pdf", detail)
        self.assertEqual(self.client.get(ROOT + "content/company/").data["results"][0]["dependencies"]["jobs"], 1)
        self.assertEqual(self.client.get(ROOT + "content/job/").data["results"][0]["dependencies"]["applications"], 1)
        self.client.force_authenticate(self.target)
        self.assertEqual(self.client.get("/api/companies/mine/").data["results"][0]["job_count"], 1)

    def test_job_reopening_deadlines_and_history(self):
        company = Company.objects.create(owner=self.target, name="Studio")
        yesterday = timezone.localdate() - timedelta(days=1)
        job = Job.objects.create(company=company, title="Analyst", deadline=yesterday, status="PUBLISHED")
        application = Application.objects.create(job=job, applicant=self.target, resume="secret.pdf")
        path = f"content/job/{job.pk}/lifecycle/"
        self.assertEqual(self.post(path, action="reopen", proposal_deadline=str(yesterday)).status_code, 400)
        self.assertEqual(self.post(path, action="reopen", deadline=str(yesterday)).status_code, 409)
        self.assertEqual(self.post(path, action="reopen", deadline=str(timezone.localdate())).status_code, 200)
        self.assertEqual(self.post(path, action="reopen").status_code, 409)
        for action in ("close", "archive", "restore", "reopen"):
            self.assertEqual(self.post(path, action=action).status_code, 200)
        self.assertEqual(job.applications.get(), application)
        self.assertTrue(Job.objects.public().filter(pk=job.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action="job_release").exists())
        self.assertEqual(self.post(path, action="close").status_code, 200)
        company.is_active = False
        company.save()
        self.assertEqual(self.post(path, action="reopen").status_code, 409)
        company.is_active = True
        company.is_moderated = True
        company.save()
        self.assertEqual(self.post(path, action="reopen").status_code, 409)
        job.refresh_from_db()
        self.assertEqual(job.status, "CLOSED")

    def test_release_is_audited_separate_and_never_discards_history(self):
        project = Project.objects.create(owner=self.target, title="New portfolio", description="Create a homepage",
            category="Design", budget_min=100, budget_max=500, delivery_days=5, status="OPEN",
            proposal_deadline=timezone.localdate())
        path = f"content/project/{project.pk}/lifecycle/"
        self.assertEqual(self.post(path, action="cancel").status_code, 200)
        self.assertEqual(self.post(path, action="release", title="wrong").status_code, 400)
        report = Report.objects.create(reporter=self.target, target_kind="project", project=project, reason="Review")
        self.assertEqual(self.post(path, action="release", title=project.title).status_code, 409)
        report.status = "RESOLVED"
        report.save()
        self.assertTrue(self.client.get(ROOT + "content/project/").data["results"][0]["can_release"])
        self.assertEqual(self.post(path, action="release", title=project.title).status_code, 200)
        self.assertEqual(self.post(path, action="release", title=project.title).status_code, 409)
        for action in ("archive", "restore"):
            self.assertEqual(self.post(path, action=action).status_code, 200)
        self.assertFalse(Project.objects.public().exists())
        for filters in ({"search": "absent"}, {"hidden": "true"}, {"status": "OPEN"}):
            self.assertEqual(self.client.get(ROOT + "content/project/", filters).data["count"], 0)
        self.assertTrue(self.client.get(ROOT + "content/project/").data["results"][0]["can_reopen"])
        self.assertEqual(self.post(path, action="reopen", proposal_deadline=str(timezone.localdate())).status_code, 200)
        self.assertEqual(self.post(path, action="cancel").status_code, 200)
        self.assertTrue(Project.objects.with_opening_history().get(pk=project.pk).staff_cancelled)
        self.assertEqual(self.post(path, action="release", title=project.title).status_code, 200)
        removal = self.post(f"projects/{project.pk}/delete/", title=project.title)
        self.assertEqual(removal.data["mode"], "soft")
        self.assertTrue(AuditLog.objects.filter(action="project_release", target_id=project.pk).exists())
        self.assertTrue(Report.objects.filter(pk=report.pk).exists())

    def test_release_cannot_bypass_bids_or_contract(self):
        project = Project.objects.create(owner=self.target, title="Portfolio", category="Design",
            budget_min=100, budget_max=500, delivery_days=5, status="OPEN", proposal_deadline=timezone.localdate())
        path = f"content/project/{project.pk}/lifecycle/"
        self.assertEqual(self.post(path, action="cancel").status_code, 200)
        bid = Proposal.objects.create(project=project, applicant=self.owner, bid_amount=120, duration_days=4)
        self.assertEqual(self.post(path, action="release", title=project.title).status_code, 409)
        bid.status = "ACCEPTED"
        bid.save()
        contract = Contract.objects.create(project=project, proposal=bid)
        self.assertEqual(self.post(path, action="release", title=project.title).status_code, 409)
        self.assertEqual(self.post(f"projects/{project.pk}/delete/", title=project.title).status_code, 409)
        self.assertTrue(Contract.objects.filter(pk=contract.pk).exists())

    def test_company_and_job_deletion(self):
        company = Company.objects.create(owner=self.target, name="Archived", is_active=False, is_verified=True)
        path = f"content/company/{company.pk}/delete/"
        self.assertEqual(self.client.get(ROOT + "content/company/", {"status": "ARCHIVED", "hidden": "false",
                         "verified": "true"}).data["count"], 1)
        self.assertEqual(self.post(path, title="Wrong").status_code, 400)
        self.assertEqual(self.post(path, title=company.name).status_code, 200)
        company = Company.objects.create(owner=self.target, name="Protected", is_active=False)
        job = Job.objects.create(company=company, title="Designer", deadline=timezone.localdate(), status="ARCHIVED")
        self.assertEqual(self.post(f"content/company/{company.pk}/delete/", title=company.name).status_code, 409)
        other = Job.objects.create(company=company, title="Writer", deadline=timezone.localdate(), status="ARCHIVED")
        self.assertEqual(self.post(f"content/job/{other.pk}/delete/", title=other.title).status_code, 200)
        Application.objects.create(job=job, applicant=self.target, resume="private.pdf")
        self.assertEqual(self.post(f"content/job/{job.pk}/delete/", title=job.title).status_code, 409)
        history = self.client.get(ROOT + "history/applications/").data["results"][0]
        self.assertNotIn("private.pdf", str(history))
        self.assertEqual(history["details"]["Job ID"], job.pk)

    def test_reopen_requires_eligibility(self):
        project = Project.objects.create(owner=self.target, title="New portfolio", description="Create a homepage",
            category="Design", budget_min=100, budget_max=500, delivery_days=5, status="CANCELLED",
            proposal_deadline=timezone.localdate())
        path = f"content/project/{project.pk}/lifecycle/"
        self.assertEqual(self.post(path, action="reopen").status_code, 400)
        self.assertEqual(self.post(path, action="reopen", proposal_deadline="2001-01-01").status_code, 400)
        self.assertEqual(self.post(path, action="reopen", proposal_deadline=str(timezone.localdate())).status_code, 200)
        self.assertEqual(self.post(path, action="cancel").status_code, 200)
        self.assertEqual(self.post(path, action="reopen", proposal_deadline=str(timezone.localdate())).status_code, 409)


@override_settings(PASSWORD_HASHERS=FAST)
class OwnerRaceTests(TransactionTestCase):
    def test_mutual_demotion(self):
        password = token_urlsafe()
        owners = [User.objects.create_superuser(f"admin{i}@example.test", password) for i in range(2)]
        barrier = Barrier(2)

        def demote(i):
            client = APIClient()
            client.force_authenticate(owners[i])
            try:
                barrier.wait(timeout=10)
                return client.post(ROOT + f"accounts/{owners[1-i].pk}/manage/",
                                   {"action": "revoke", "current_password": password, "reason": "Concurrent revoke"},
                                   format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(demote, range(2)), [200, 403])
        self.assertEqual(User.objects.filter(is_active=True, is_staff=True, is_superuser=True).count(), 1)
