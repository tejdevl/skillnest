from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from applications.models import Application
from applications.resumes import PrivateResumeStorage
from companies.models import Company
from freelancing.models import Project
from jobs.models import Job
from moderation.models import AuditLog
from skills.models import Skill

from .demo import MEMBER_EMAIL, RECRUITER_EMAIL
from .models import DemoDataset, User, UserProfile


class DemoDatasetTests(TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        private = PrivateResumeStorage(location=directory / "private")
        self.enterContext(patch.object(UserProfile._meta.get_field("avatar"), "storage", private))
        self.enterContext(override_settings(MEDIA_ROOT=directory / "media"))
        self.enterContext(patch("accounts.management.commands.seed_demo.require_demo_database"))
        self.password_file = directory / "password"
        self.password_file.write_text(uuid4().hex, encoding="utf-8")
        self.output = StringIO()

    def seed(self):
        call_command("seed_demo", confirm_demo=True, password_file=self.password_file, stdout=self.output)

    def cleanup(self):
        call_command("seed_demo", confirm_demo=True, cleanup=True, stdout=self.output)

    def test_seed_and_cleanup_are_idempotent_and_preserve_unrelated_data(self):
        existing = User.objects.create_user(email="existing@example.test", first_name="Existing")
        self.seed()
        member = User.objects.get(email=MEMBER_EMAIL)
        recruiter = User.objects.get(email=RECRUITER_EMAIL)
        initial_password = member.password
        RefreshToken.for_user(member)
        UserProfile.objects.filter(user=member).update(headline="Edited demo profile")
        self.password_file.write_text(uuid4().hex, encoding="utf-8")
        self.seed()
        member.refresh_from_db()
        self.assertEqual(member.password, initial_password)
        self.assertEqual(member.profile.headline, "Edited demo profile")
        self.assertEqual(Company.objects.filter(owner=recruiter, name__startswith="Demo").count(), 5)
        self.assertEqual(Job.objects.filter(company__owner=recruiter, status=Job.Status.PUBLISHED).count(), 5)
        self.assertEqual(Project.objects.filter(owner=recruiter, status=Project.Status.OPEN).count(), 5)
        files = [member.profile.avatar, recruiter.profile.avatar, *[company.logo for company in Company.objects.all()]]
        for picture in files:
            self.assertTrue(picture.storage.exists(picture.name))
        company = Company.objects.first()
        company_storage = company.logo.storage
        other_file = company_storage.save(f"companies/{company.slug}/{uuid4().hex}.png", ContentFile(b"other catalog"))
        catalog_size = Skill.objects.count()
        client = APIClient()
        for endpoint, query in (
            ("/api/companies/", {"search": "Lavender Harbor", "location": "Pune"}),
            ("/api/jobs/", {"search": "Frontend Engineer", "work_mode": "HYBRID"}),
            ("/api/projects/", {"search": "merchant dashboard", "category": "Web development"}),
        ):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(client.get(endpoint, query).data["count"], 1)
        with self.captureOnCommitCallbacks(execute=True):
            self.cleanup()
        self.cleanup()
        self.assertFalse(DemoDataset.objects.exists())
        self.assertEqual(list(User.objects.values_list("pk", flat=True)), [existing.pk])
        self.assertFalse(Company.objects.exists())
        self.assertFalse(Job.objects.exists())
        self.assertFalse(Project.objects.exists())
        self.assertEqual(Skill.objects.count(), catalog_size)
        for picture in files:
            self.assertFalse(picture.storage.exists(picture.name))
        self.assertTrue(company_storage.exists(other_file))

    def test_seed_refuses_a_conflicting_account(self):
        existing = User.objects.create_user(email=MEMBER_EMAIL, first_name="Existing")
        with self.assertRaisesMessage(CommandError, "already in use"):
            self.seed()
        existing.refresh_from_db()
        self.assertEqual(existing.first_name, "Existing")
        self.assertFalse(DemoDataset.objects.exists())
        self.assertFalse(Company.objects.exists())

    def test_cleanup_rolls_back_when_a_demo_job_has_an_application(self):
        self.seed()
        applicant = User.objects.create_user(email="applicant@example.test")
        application = Application.objects.create(job=Job.objects.first(), applicant=applicant, resume="test.pdf")
        with self.assertRaisesMessage(CommandError, "protected history"):
            self.cleanup()
        self.assertTrue(Application.objects.filter(pk=application.pk).exists())
        self.assertTrue(DemoDataset.objects.exists())
        self.assertEqual(Company.objects.count(), 5)
        self.assertEqual(Job.objects.count(), 5)
        self.assertEqual(Project.objects.count(), 5)

    def test_cleanup_refuses_to_remove_a_moderated_project(self):
        self.seed()
        staff = User.objects.create_user(email="staff@example.test", is_staff=True)
        project = Project.objects.first()
        audit = AuditLog.objects.create(
            actor=staff, action="content_visibility", target_kind="project", target_id=project.pk,
            reason="Reviewed demonstration listing", before={"hidden": False}, after={"hidden": True},
        )
        with self.assertRaisesMessage(CommandError, "protected moderation history"):
            self.cleanup()
        self.assertTrue(AuditLog.objects.filter(pk=audit.pk).exists())
        self.assertTrue(Project.objects.filter(pk=project.pk).exists())
        self.assertEqual(Job.objects.count(), 5)
