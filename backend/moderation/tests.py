from secrets import token_urlsafe
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.db import DatabaseError, transaction
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase
from rest_framework.throttling import ScopedRateThrottle

from accounts.models import User
from applications.models import Application
from companies.models import Company
from freelancing.models import Contract
from jobs.models import Job
from messaging.models import Conversation, Message
from messaging.tests import ContextFixtures
from reviews.models import Review

from .models import AuditLog, Report


ADMIN = "/api/admin/"
REPORTS = "/api/reports/"


class ModerationTests(ContextFixtures, APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_contexts()
        cls.admin = User.objects.create_superuser(email="moderator@example.test")
        cls.staff = User.objects.create_user(email="staff@example.test", is_staff=True)

    def grant(self, user, *permissions):
        for app_label, codename in (permission.split(".") for permission in permissions):
            user.user_permissions.add(Permission.objects.get(content_type__app_label=app_label, codename=codename))
        user.refresh_from_db()
        return User.objects.get(pk=user.pk)

    def report(self, kind, pk, **overrides):
        return self.client.post(
            REPORTS, {"target_type": kind, "target_id": pk, "reason": "Please review this.", **overrides}, format="json",
        )

    def test_staff_and_model_permissions_are_required_per_action(self):
        path = ADMIN + "stats/"
        self.assertEqual(self.client.get(path).status_code, 401)
        member = self.grant(self.member, "moderation.view_dashboard", "accounts.view_user")
        self.client.force_authenticate(member)
        self.assertEqual(self.client.get(path).status_code, 403)
        staff = self.grant(self.staff, "moderation.view_dashboard", "jobs.view_job", "companies.change_company")
        self.client.force_authenticate(staff)
        stats = self.client.get(path)
        self.assertEqual(stats.status_code, 200, stats.data)
        self.assertEqual(set(stats.data), {"jobs"})
        self.assertEqual(stats.data["jobs"]["total"], 1)
        self.assertEqual(self.client.get(ADMIN + "accounts/").status_code, 403)
        self.assertEqual(self.client.get(ADMIN + "content/project/").status_code, 403)
        self.assertEqual(self.client.patch(ADMIN + f"companies/{self.company.pk}/verification/").status_code, 403)
        self.assertEqual(self.client.patch(ADMIN + f"content/job/{self.job.pk}/visibility/").status_code, 403)
        self.assertEqual(self.client.get(ADMIN + "audit/").status_code, 403)

    def test_reports_validate_access_duplicates_and_scope_personal_history(self):
        self.assertEqual(self.report("job", self.job.pk).status_code, 401)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.report("job", self.job.pk, reason=" ").status_code, 400)
        self.assertEqual(self.report("job", self.job.pk, status="RESOLVED", reporter=self.other.pk).status_code, 400)
        response = self.report("job", self.job.pk)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], Report.Status.PENDING)
        self.assertEqual(self.report("job", self.job.pk).status_code, 409)
        self.assertEqual(self.client.get(REPORTS).data["count"], 1)
        self.job.status = Job.Status.DRAFT
        self.job.save(update_fields=["status"])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(REPORTS).data["count"], 0)
        self.assertEqual(self.report("job", self.job.pk).status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.report("job", self.job.pk).status_code, 201)

    def test_reported_company_survives_archive_and_permanent_delete(self):
        company = Company.objects.create(owner=self.owner, name="New company", industry="Technology", location="Pune")
        self.client.force_authenticate(self.member)
        self.assertEqual(self.report("company", company.pk).status_code, 201)
        self.client.force_authenticate(self.owner)
        url = f"/api/companies/{company.slug}/"
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(f"/api/companies/mine/{company.slug}/permanent-delete/").status_code, 409)
        self.assertTrue(Company.objects.filter(pk=company.pk).exists())

    def test_hide_resolution_and_restore_preserve_business_history(self):
        application = self.make_application()
        self.client.force_authenticate(self.member)
        report = self.report("job", self.job.pk).data
        self.client.force_authenticate(self.admin)
        resolve = ADMIN + f"reports/{report['id']}/resolve/"
        self.assertEqual(self.client.post(resolve, {"action": "hide", "reason": " "}, format="json").status_code, 400)
        action = {"action": "hide", "reason": "Listing violated posting rules"}
        resolved = self.client.post(resolve, action, format="json")
        self.assertEqual(resolved.status_code, 200, resolved.data)
        self.assertEqual(resolved.data["resolution_reason"], action["reason"])
        self.assertEqual(self.client.post(resolve, action, format="json").status_code, 409)
        self.assertEqual(self.client.get(reverse("job-detail", args=[self.job.pk])).status_code, 404)
        self.assertTrue(Application.objects.filter(pk=application.pk).exists())
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, Job.Status.PUBLISHED)
        self.assertTrue(self.job.is_moderated)
        self.assertEqual(AuditLog.objects.count(), 2)
        self.client.force_authenticate(self.owner)
        owner_edit = self.client.patch(reverse("my-job-detail", args=[self.job.pk]), {"is_moderated": False}, format="json")
        self.assertEqual(owner_edit.status_code, 200)
        self.assertTrue(owner_edit.data["is_moderated"])
        self.client.force_authenticate(self.admin)
        toggle = ADMIN + f"content/job/{self.job.pk}/visibility/"
        self.assertEqual(self.client.patch(toggle, {"hidden": False, "reason": "Correction verified"}, format="json").status_code, 200)
        self.assertEqual(self.client.get(reverse("job-detail", args=[self.job.pk])).status_code, 200)
        self.assertEqual(AuditLog.objects.count(), 3)

    def test_staff_cannot_decide_own_report_and_moderation_is_atomic(self):
        self.client.force_authenticate(self.admin)
        own = self.report("project", self.project.pk).data["id"]
        self.assertEqual(self.client.post(ADMIN + f"reports/{own}/resolve/", {"action": "dismiss", "reason": "Test"}).status_code, 403)
        self.client.force_authenticate(self.member)
        report = self.report("project", self.project.pk).data["id"]
        self.client.force_authenticate(self.admin)
        with patch("moderation.services.audit", side_effect=RuntimeError("Simulated audit write failure")):
            with self.assertRaises(RuntimeError):
                self.client.post(ADMIN + f"reports/{report}/resolve/", {"action": "hide", "reason": "Violates guidelines"})
        self.project.refresh_from_db()
        self.assertFalse(self.project.is_moderated)
        self.assertEqual(Report.objects.get(pk=report).status, Report.Status.PENDING)
        self.assertFalse(AuditLog.objects.exists())

    def test_moderated_company_and_project_are_hidden_while_owner_history_remains(self):
        self.client.force_authenticate(self.admin)
        for kind, pk in (("company", self.company.pk), ("project", self.project.pk)):
            path = ADMIN + f"content/{kind}/{pk}/visibility/"
            response = self.client.patch(path, {"hidden": True, "reason": "Listing review pending"}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
        self.client.force_authenticate(self.member)
        for name, argument in (("company-detail", self.company.slug), ("job-detail", self.job.pk),
                               ("project-detail", self.project.pk)):
            self.assertEqual(self.client.get(reverse(name, args=[argument])).status_code, 404)
        self.assertEqual(self.client.post(reverse("submit-proposal", args=[self.project.pk]), {}).status_code, 404)
        self.assertFalse(Job.objects.public().filter(pk=self.job.pk).exists())
        self.client.force_authenticate(self.owner)
        job = self.client.get(reverse("my-job-detail", args=[self.job.pk]))
        project = self.client.get(reverse("my-project", args=[self.project.pk]))
        self.assertTrue(job.data["company_moderated"])
        self.assertEqual(job.data["status"], Job.Status.PUBLISHED)
        self.assertTrue(project.data["is_moderated"])
        self.assertEqual(project.data["status"], "OPEN")

    def test_reported_message_has_audited_narrow_evidence_and_stays_private(self):
        thread = Conversation.objects.create(application=self.make_application(), owner=self.owner, applicant=self.member)
        message = Message.objects.create(conversation=thread, sender=self.owner, text="Reported private text")
        unrelated = Message.objects.create(conversation=thread, sender=self.member, text="Other private text")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.report("message", message.pk).status_code, 404)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.report("message", unrelated.pk).status_code, 404)
        report = self.report("message", message.pk)
        self.assertEqual(report.status_code, 201, report.data)
        report_id = report.data["id"]
        evidence = ADMIN + f"reports/{report_id}/evidence/"
        staff = self.grant(self.staff, "moderation.view_report")
        self.client.force_authenticate(staff)
        listing = self.client.get(ADMIN + "reports/")
        self.assertEqual(listing.status_code, 200)
        self.assertNotIn(message.text, str(listing.data))
        self.assertEqual(self.client.post(evidence, {"reason": "Check the report"}).status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(f"/api/messages/conversations/{thread.pk}/messages/").status_code, 404)
        self.assertEqual(self.client.get(reverse("application-resume", args=[thread.application_id])).status_code, 404)
        self.assertEqual(self.client.post(evidence, {"reason": " "}).status_code, 400)
        access = self.client.post(evidence, {"reason": "Investigate this message"})
        self.assertEqual(access.data["text"], message.text)
        self.assertNotIn(unrelated.text, str(access.data))
        self.assertIn("no-store", access["Cache-Control"])
        self.assertNotIn(message.text, str(self.client.get(ADMIN + "audit/").data))
        audit = AuditLog.objects.get()
        self.assertEqual(audit.action, "message_evidence_access")
        for mutate in (lambda: AuditLog.objects.update(reason="replace"), lambda: AuditLog.objects.all().delete()):
            with self.assertRaises(DatabaseError), transaction.atomic():
                mutate()
        self.assertEqual(self.client.post(ADMIN + f"reports/{report_id}/resolve/", {
            "action": "resolve", "reason": "Investigated",
        }).status_code, 200)
        self.assertEqual(self.client.post(evidence, {"reason": "Inspect again"}).status_code, 404)
        self.assertEqual(thread.messages.count(), 2)

    def test_company_verification_and_review_moderation_use_model_permissions(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(ADMIN + "accounts/").status_code, 200)
        path = ADMIN + f"companies/{self.company.pk}/verification/"
        self.assertEqual(self.client.patch(path, {"verified": True, "reason": "Verified profile"}, format="json").status_code, 200)
        self.company.refresh_from_db()
        self.assertTrue(self.company.is_verified)
        contract = Contract.objects.create(project=self.project, proposal=self.make_proposal(), status=Contract.Status.COMPLETED)
        review = Review.objects.create(contract=contract, reviewer=self.owner, recipient=self.member, rating=5, feedback="Great work")
        self.client.force_authenticate(self.member)
        reported = self.report("review", review.pk)
        self.assertEqual(reported.status_code, 201)
        self.client.force_authenticate(self.admin)
        path = ADMIN + f"reports/{reported.data['id']}/resolve/"
        self.assertEqual(self.client.post(path, {"action": "hide", "reason": "Privacy complaint"}).status_code, 200)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get(reverse("public-user-reviews", args=[self.member.pk])).data["count"], 0)
        history = self.client.get(reverse("contract-reviews", args=[contract.pk])).data
        self.assertTrue(history["results"][0]["is_moderated"])

    def test_account_deactivation_revokes_existing_access_and_refresh_even_after_reactivation(self):
        password = token_urlsafe(25)
        self.member.set_password(password)
        self.member.save(update_fields=["password"])
        browser = APIClient()
        credentials = {"email": self.member.email, "password": password}
        login = browser.post(reverse("token_obtain_pair"), credentials, format="json").data
        self.client.force_authenticate(self.admin)
        route = ADMIN + f"accounts/{self.member.pk}/status/"
        self.assertEqual(self.client.patch(route, {"active": False, "reason": "Review", "role": "RECRUITER"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(ADMIN + f"accounts/{self.staff.pk}/status/",
                                          {"active": False, "reason": "Review"}, format="json").status_code, 403)
        self.assertEqual(self.client.patch(route, {"active": False, "reason": "Review"}, format="json").status_code, 200)
        self.assertEqual(browser.post(reverse("token_obtain_pair"), credentials, format="json").status_code, 401)
        self.assertEqual(browser.get(reverse("auth_me"), HTTP_AUTHORIZATION="Bearer " + login["access"]).status_code, 401)
        self.assertEqual(self.client.patch(route, {"active": True, "reason": "Verified"}, format="json").status_code, 200)
        self.assertEqual(browser.get(reverse("auth_me"), HTTP_AUTHORIZATION="Bearer " + login["access"]).status_code, 401)
        self.assertEqual(browser.post(reverse("token_refresh"), {"refresh": login["refresh"]}, format="json").status_code, 401)
        new = browser.post(reverse("token_obtain_pair"), credentials, format="json").data
        self.assertEqual(browser.get(reverse("auth_me"), HTTP_AUTHORIZATION="Bearer " + new["access"]).status_code, 200)
        self.assertEqual(AuditLog.objects.filter(action="account_status").count(), 2)

    def test_django_admin_viewers_cannot_act_and_staff_cannot_change_credentials(self):
        staff = self.grant(self.staff, "jobs.view_job", "accounts.change_user")
        self.client.force_login(staff)
        changelist = reverse("admin:jobs_job_changelist")
        self.assertNotContains(self.client.get(changelist), "Close selected published jobs")
        self.client.post(changelist, {"action": "close_jobs", "_selected_action": self.job.pk, "moderation_reason": "Test"})
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, Job.Status.PUBLISHED)
        self.assertEqual(self.client.get(reverse("admin:auth_user_password_change", args=[self.member.pk])).status_code, 403)
        route = reverse("admin:accounts_user_change", args=[self.member.pk])
        edit = {"first_name": "Updated", "email": "changed@example.test", "role": "RECRUITER", "is_staff": "on", "is_superuser": "on"}
        self.assertEqual(self.client.post(route, edit).status_code, 302)
        self.member.refresh_from_db()
        self.assertEqual(self.member.first_name, "Updated")
        self.assertEqual(self.member.email, "member@example.test")
        self.assertEqual(self.member.role, User.Role.MEMBER)
        self.assertFalse(self.member.is_staff or self.member.is_superuser)

    def test_login_throttle_uses_connection_address_by_default(self):
        cache.clear()
        self.addCleanup(cache.clear)
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"login": "1/minute"}):
            endpoint = reverse("token_obtain_pair")
            self.assertEqual(self.client.post(endpoint, {}, HTTP_X_FORWARDED_FOR="192.0.2.1").status_code, 400)
            response = self.client.post(endpoint, {}, HTTP_X_FORWARDED_FOR="192.0.2.2")
            self.assertEqual(response.status_code, 429)
            self.assertIn("Retry-After", response)
