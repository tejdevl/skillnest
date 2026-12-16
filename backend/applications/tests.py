from base64 import b64decode
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import ProtectedError
from django.urls import reverse
from pypdf import PdfWriter
from rest_framework.test import APITestCase

from companies.models import Company
from jobs.models import Job, today

from .models import Application
from .resumes import MAX_RESUME_BYTES, PrivateResumeStorage


User = get_user_model()


def pdf(encrypted=False):
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    if encrypted:
        writer.encrypt("test-password")
    writer.write(output)
    return output.getvalue()


class ApplicationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(email="owner@example.test", role=User.Role.RECRUITER)
        cls.other = User.objects.create_user(email="other@example.test", role=User.Role.RECRUITER)
        cls.member = User.objects.create_user(email="member@example.test", first_name="Test", last_name="Candidate")
        cls.stranger = User.objects.create_user(email="stranger@example.test")
        cls.company = Company.objects.create(owner=cls.owner, name="Blue Peak", industry="Technology", location="Pune")
        cls.job = Job.objects.create(
            company=cls.company, title="Engineer", description="Build a product", requirements="Python", location="Pune",
            work_mode="REMOTE", employment_type="FULL_TIME", deadline=today(), status=Job.Status.PUBLISHED,
        )

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.storage = PrivateResumeStorage(location=directory)
        self.enterContext(patch.object(Application._meta.get_field("resume"), "storage", self.storage))

    def apply(self, **overrides):
        data = {
            "job": self.job.pk, "resume": SimpleUploadedFile("resume.pdf", pdf(), "application/pdf"),
            "cover_letter": "  Interested in this role. ",
        }
        return self.client.post(reverse("application-create"), data | overrides, format="multipart")

    def submit(self):
        self.client.force_authenticate(self.member)
        response = self.apply()
        self.assertEqual(response.status_code, 201, response.data)
        return Application.objects.get(pk=response.data["id"])

    def review(self, application, status, job=None):
        url = reverse("application-review", args=[(job or application.job).pk, application.pk])
        return self.client.post(url, {"status": status})

    def test_apply_requires_member_saves_one_application_and_ignores_identity_and_status(self):
        self.assertEqual(self.apply().status_code, 401)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.apply().status_code, 403)
        self.client.force_authenticate(self.member)
        created = self.apply(applicant=self.stranger.pk, status="ACCEPTED")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertNotIn("resume", created.data)
        application = Application.objects.get()
        self.assertEqual(application.applicant, self.member)
        self.assertEqual(application.status, "APPLIED")
        self.assertEqual(application.cover_letter, "Interested in this role.")
        self.assertEqual(self.apply().status_code, 409)
        self.assertEqual(len(list(Path(self.storage.location).rglob("*.pdf"))), 1)
        counts = self.client.get(reverse("my-application-counts")).data
        self.assertEqual((counts["total"], counts["applied"]), (1, 1))
        job = self.client.get(reverse("job-detail", args=[self.job.pk]))
        self.assertEqual(job.data["application_id"], application.pk)
        self.assertIn("no-store", job["Cache-Control"])
        self.client.force_authenticate(self.stranger)
        self.assertEqual(self.client.get(reverse("my-application-list")).data["count"], 0)
        self.assertIsNone(self.client.get(reverse("job-detail", args=[self.job.pk])).data["application_id"])

    def test_unavailable_jobs_and_archived_companies_reject_applications(self):
        self.client.force_authenticate(self.member)
        for status in ("DRAFT", "CLOSED", "ARCHIVED"):
            Job.objects.filter(pk=self.job.pk).update(status=status)
            self.assertEqual(self.apply().status_code, 404)
        Job.objects.filter(pk=self.job.pk).update(status="PUBLISHED", deadline=today() - timedelta(days=1))
        self.assertEqual(self.apply().status_code, 404)
        Job.objects.filter(pk=self.job.pk).update(deadline=today())
        Company.objects.filter(pk=self.company.pk).update(is_active=False)
        self.assertEqual(self.apply().status_code, 404)
        self.assertFalse(Application.objects.exists())
        self.assertFalse(list(Path(self.storage.location).rglob("*.pdf")))

    def test_upload_checks_extension_size_format_encryption_and_cover_letter(self):
        self.client.force_authenticate(self.member)
        for name, content in [
            ("resume.txt", pdf()), ("resume.pdf", b"<html>bad</html>"),
            ("resume.pdf", b"%PDF-1.7\nNot a PDF\n%%EOF"),
            ("resume.pdf", pdf(encrypted=True)), ("resume.pdf", b" " * (MAX_RESUME_BYTES + 1)),
        ]:
            with self.subTest(name=name, size=len(content)):
                response = self.apply(resume=SimpleUploadedFile(name, content, "application/pdf"))
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn("resume", response.data)
        self.assertEqual(self.apply(cover_letter="x" * 5001).status_code, 400)
        self.assertEqual(self.apply(cover_letter="").status_code, 201)

    def test_private_resume_only_downloadable_by_applicant_or_owning_recruiter(self):
        application = self.submit()
        self.assertRegex(application.resume.name, r"^applications/[a-f0-9]{32}\.pdf$")
        with self.assertRaises(NotImplementedError):
            _ = application.resume.url
        self.assertEqual(self.client.get(f"/media/{application.resume.name}").status_code, 404)
        url = reverse("application-resume", args=[application.pk])
        for user, status in [(None, 401), (self.stranger, 404), (self.other, 404), (self.member, 200), (self.owner, 200)]:
            self.client.force_authenticate(user)
            response = self.client.get(url)
            self.assertEqual(response.status_code, status)
            if status == 200:
                self.assertEqual(response["Content-Type"], "application/pdf")
                self.assertEqual(response["Content-Disposition"], 'attachment; filename="resume.pdf"')
                self.assertIn("no-store", response["Cache-Control"])
                self.assertEqual(response["X-Content-Type-Options"], "nosniff")
                self.assertEqual(b"".join(response.streaming_content), pdf())
        preview = self.client.get(url, {"preview": "1"})
        self.assertIn("no-store", preview["Cache-Control"])
        self.assertEqual(b64decode(preview.data["pdf"]), pdf())
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url, {"preview": "1"}).status_code, 404)

    def test_review_enforces_job_ownership_and_valid_terminal_transitions(self):
        application = self.submit()
        applicants = reverse("job-applicants", args=[self.job.pk])
        self.assertEqual(self.client.get(applicants).status_code, 403)
        self.assertEqual(self.review(application, "SHORTLISTED").status_code, 403)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(applicants).status_code, 404)
        self.assertEqual(self.review(application, "SHORTLISTED").status_code, 404)
        self.client.force_authenticate(self.owner)
        data = self.client.get(applicants).data["results"][0]
        self.assertEqual((data["email"], data["name"]), (self.member.email, "Test Candidate"))
        self.assertNotIn("resume", data)
        second = Job.objects.create(
            company=self.company, title="Other job", description="Build", requirements="Python",
            location="Pune", work_mode="REMOTE", employment_type="FULL_TIME", deadline=today(),
        )
        self.assertEqual(self.review(application, "SHORTLISTED", job=second).status_code, 404)
        self.assertEqual(self.review(application, "WITHDRAWN").status_code, 409)
        self.assertEqual(self.review(application, "SHORTLISTED").status_code, 200)
        self.assertEqual(self.review(application, "ACCEPTED").status_code, 200)
        self.assertEqual(self.review(application, "REJECTED").status_code, 409)
        self.assertEqual(self.client.get(applicants, {"status": "ACCEPTED"}).data["count"], 1)
        self.assertEqual(self.client.get(applicants, {"status": "APPLIED"}).data["count"], 0)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.post(reverse("application-withdraw", args=[application.pk])).status_code, 409)

    def test_member_withdraws_only_own_pending_application_even_after_archive(self):
        application = self.submit()
        url = reverse("application-withdraw", args=[application.pk])
        self.client.force_authenticate(self.stranger)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(url).status_code, 403)
        Company.objects.filter(pk=self.company.pk).update(is_active=False)
        self.assertEqual(self.review(application, "REJECTED").status_code, 409)
        self.assertEqual(self.client.get(reverse("job-applicants", args=[self.job.pk])).data["results"][0]["status_options"], [])
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.post(url).data["status"], "WITHDRAWN")
        self.assertEqual(self.client.post(url).status_code, 409)
        Company.objects.filter(pk=self.company.pk).update(is_active=True)
        self.assertEqual(self.apply().status_code, 409)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.review(application, "REJECTED").status_code, 409)

    def test_application_and_company_history_cannot_cascade(self):
        self.submit()
        for instance in (self.member, self.job, self.company, self.owner):
            with self.subTest(model=type(instance).__name__), self.assertRaises(ProtectedError):
                instance.delete()
        self.assertEqual(Application.objects.count(), 1)
