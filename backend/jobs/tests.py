from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from django.urls import reverse
from rest_framework.test import APITestCase

from applications.models import Application
from companies.models import Company
from moderation.models import AuditLog, ReportTarget
from skills.models import Skill

from .models import Job, SavedJob, today


User = get_user_model()


class JobTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.recruiter = User.objects.create_user(email="owner@example.test", role=User.Role.RECRUITER)
        cls.other = User.objects.create_user(email="other@example.test", role=User.Role.RECRUITER)
        cls.member = User.objects.create_user(email="member@example.test")
        cls.company = Company.objects.create(owner=cls.recruiter, name="Blue Peak", industry="Technology", location="Pune")
        cls.second = Company.objects.create(owner=cls.recruiter, name="North Peak", industry="Technology", location="Pune")
        cls.other_company = Company.objects.create(owner=cls.other, name="Other Peak", industry="Technology", location="Pune")

    def fields(self, **overrides):
        return {
            "title": "Frontend engineer", "description": "Develop product interfaces",
            "requirements": "Accessibility experience", "location": "Pune", "work_mode": "HYBRID",
            "employment_type": "FULL_TIME", "experience": 2, "vacancies": 3, "deadline": today(), **overrides,
        }

    def make_job(self, status=Job.Status.PUBLISHED, **changes):
        return Job.objects.create(**self.fields(company=self.company, status=status, **changes))

    def create(self, **changes):
        return self.client.post(reverse("my-job-list"), self.fields(company=self.company.slug) | changes, format="json")

    def transition(self, job, status):
        return self.client.post(reverse("my-job-status", args=[job.pk]), {"status": status})

    def restore(self, job):
        return self.client.post(reverse("my-job-restore", args=[job.pk]))

    def test_only_recruiter_owner_can_manage_jobs_and_company_is_immutable(self):
        self.assertEqual(self.create().status_code, 401)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.create().status_code, 403)
        self.assertEqual(self.client.get(reverse("my-job-list")).status_code, 403)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.create().status_code, 400)
        job = self.make_job()
        detail = reverse("my-job-detail", args=[job.pk])
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.client.patch(detail, {"title": "Changed"}).status_code, 404)
        self.assertEqual(self.transition(job, Job.Status.CLOSED).status_code, 404)
        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.client.patch(detail, {"company": self.second.slug}).status_code, 400)
        self.assertEqual(self.client.patch(detail, {"title": "Updated", "status": "ARCHIVED"}).status_code, 200)
        job.refresh_from_db()
        self.assertEqual(job.company, self.company)
        self.assertEqual(job.status, Job.Status.PUBLISHED)
        self.assertEqual(job.title, "Updated")

    def test_drafts_reuse_normalized_skills_and_require_explicit_publication(self):
        self.client.force_authenticate(self.recruiter)
        first = self.create(status="PUBLISHED", required_skills=["  React  ", "react", "C++", "  Data    Analysis "])
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(first.data["status"], "DRAFT")
        self.assertEqual(set(first.data["required_skills"]), {"React", "C++", "Data Analysis"})
        second = self.create(required_skills=["REACT", "data analysis"])
        self.assertEqual(set(second.data["required_skills"]), {"React", "Data Analysis"})
        self.assertEqual(Skill.objects.count(), 3)
        self.assertEqual(self.client.get(reverse("job-list")).data["count"], 0)
        self.assertEqual(self.transition(Job.objects.get(pk=first.data["id"]), "PUBLISHED").status_code, 200)
        self.assertEqual(self.client.get(reverse("job-list")).data["count"], 1)

    def test_state_transitions_and_expired_deadlines(self):
        job = self.make_job(Job.Status.DRAFT)
        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.transition(job, "CLOSED").status_code, 409)
        self.assertEqual(self.transition(job, "PUBLISHED").status_code, 200)
        self.assertEqual(self.transition(job, "ARCHIVED").status_code, 409)
        self.assertEqual(self.transition(job, "PUBLISHED").status_code, 409)
        self.assertEqual(self.transition(job, "CLOSED").status_code, 200)
        Job.objects.filter(pk=job.pk).update(deadline=today() - timedelta(days=1))
        self.assertEqual(self.transition(job, "PUBLISHED").status_code, 409)
        detail = reverse("my-job-detail", args=[job.pk])
        self.assertEqual(self.client.patch(detail, {"deadline": today()}).status_code, 200)
        self.assertEqual(self.transition(job, "PUBLISHED").status_code, 200)
        self.assertEqual(self.transition(job, "CLOSED").status_code, 200)
        self.assertEqual(self.transition(job, "ARCHIVED").status_code, 200)
        self.assertEqual(self.transition(job, "PUBLISHED").status_code, 409)
        self.assertEqual(self.client.patch(detail, {"title": "Changed"}).status_code, 409)

    def test_unarchiving_a_draft_keeps_it_private_and_refreshes_company_counts(self):
        job = self.make_job(Job.Status.DRAFT)
        Job.objects.create(**self.fields(company=self.second, status=Job.Status.ARCHIVED))
        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.transition(job, Job.Status.ARCHIVED).status_code, 200)
        detail = reverse("my-job-detail", args=[job.pk])
        counts = reverse("my-job-counts")
        self.assertTrue(self.client.get(detail).data["can_restore"])
        self.assertEqual(self.client.get(counts, {"company": self.company.slug}).data["archived"], 1)

        response = self.restore(job)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], Job.Status.DRAFT)
        self.assertFalse(response.data["can_restore"])
        self.assertEqual(self.client.get(reverse("job-detail", args=[job.pk])).status_code, 404)
        self.assertEqual(self.restore(job).status_code, 409)
        self.assertEqual(self.client.get(counts).data["archived"], 1)
        company_counts = self.client.get(counts, {"company": self.company.slug}).data
        self.assertEqual((company_counts["archived"], company_counts["draft"]), (0, 1))
        self.assertEqual(self.client.get(counts, {"company": self.other_company.slug}).data["total"], 0)

    def test_unarchived_published_job_requires_explicit_publication_and_current_deadline(self):
        job = self.make_job(Job.Status.DRAFT)
        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.transition(job, Job.Status.PUBLISHED).status_code, 200)
        job.refresh_from_db()
        published_at = job.published_at
        self.assertEqual(self.transition(job, Job.Status.CLOSED).status_code, 200)
        self.assertEqual(self.transition(job, Job.Status.ARCHIVED).status_code, 200)
        Job.objects.filter(pk=job.pk).update(deadline=today() - timedelta(days=1))

        self.assertEqual(self.restore(job).data["status"], Job.Status.CLOSED)
        job.refresh_from_db()
        self.assertEqual(job.published_at, published_at)
        self.assertEqual(self.client.get(reverse("job-detail", args=[job.pk])).status_code, 404)
        self.assertEqual(self.transition(job, Job.Status.PUBLISHED).status_code, 409)
        self.assertEqual(self.client.patch(reverse("my-job-detail", args=[job.pk]), {"deadline": today()}).status_code, 200)
        self.company.is_active = False
        self.company.save(update_fields=["is_active"])
        self.assertEqual(self.transition(job, Job.Status.PUBLISHED).status_code, 409)
        self.company.is_active = True
        self.company.save(update_fields=["is_active"])
        self.assertEqual(self.transition(job, Job.Status.PUBLISHED).status_code, 200)

    def test_legacy_archive_with_applicants_restores_closed_and_preserves_history(self):
        job = self.make_job(Job.Status.ARCHIVED)
        application = Application.objects.create(
            job=job, applicant=self.member, resume="applications/history.pdf",
            status=Application.Status.SHORTLISTED, cover_letter="Previously submitted",
        )
        SavedJob.objects.create(member=self.member, job=job)
        self.client.force_authenticate(self.recruiter)
        response = self.restore(job)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], Job.Status.CLOSED)
        self.assertEqual(response.data["application_count"], 1)
        applicants = self.client.get(reverse("job-applicants", args=[job.pk])).data["results"]
        self.assertEqual([(item["id"], item["status"]) for item in applicants], [(application.pk, application.status)])
        preserved = Application.objects.get(pk=application.pk)
        self.assertEqual((preserved.resume.name, preserved.cover_letter, preserved.updated_at),
                         (application.resume.name, application.cover_letter, application.updated_at))
        self.assertTrue(SavedJob.objects.filter(job=job, member=self.member).exists())
        self.assertEqual(self.client.get(reverse("job-list")).data["count"], 0)

    def test_unarchiving_requires_recruiter_ownership_and_archived_status(self):
        job = self.make_job(Job.Status.ARCHIVED)
        self.assertEqual(self.restore(job).status_code, 401)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.restore(job).status_code, 403)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.restore(job).status_code, 404)
        self.client.force_authenticate(self.recruiter)
        for status in (Job.Status.DRAFT, Job.Status.PUBLISHED, Job.Status.CLOSED):
            with self.subTest(status=status):
                self.assertEqual(self.restore(self.make_job(status)).status_code, 409)
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.ARCHIVED)

    def test_moderation_and_inactive_company_block_unarchiving(self):
        job = self.make_job(Job.Status.ARCHIVED)
        self.client.force_authenticate(self.recruiter)
        detail = reverse("my-job-detail", args=[job.pk])
        for model, field, value in (
            (self.company, "is_active", False), (self.company, "is_moderated", True), (job, "is_moderated", True),
        ):
            with self.subTest(field=field, model=type(model).__name__):
                setattr(model, field, value)
                model.save(update_fields=[field])
                self.assertFalse(self.client.get(detail).data["can_restore"])
                self.assertEqual(self.restore(job).status_code, 409)
                setattr(model, field, not value)
                model.save(update_fields=[field])
        staff = User.objects.create_superuser(email="staff@example.test")
        AuditLog.objects.create(
            actor=staff, action="listing_status", target_kind=ReportTarget.JOB, target_id=job.pk,
            before={"status": Job.Status.CLOSED}, after={"status": Job.Status.ARCHIVED}, reason="Staff archive",
        )
        self.assertFalse(self.client.get(detail).data["can_restore"])
        self.assertEqual(self.restore(job).status_code, 409)
        self.assertTrue(AuditLog.objects.filter(target_kind=ReportTarget.JOB, target_id=job.pk).exists())
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.ARCHIVED)

    def test_field_validation_and_nullable_salary(self):
        self.client.force_authenticate(self.recruiter)
        for invalid in [
            {"title": "  "}, {"description": 30}, {"requirements": ""}, {"location": " "},
            {"work_mode": "OFFSITE"}, {"employment_type": "ANY"}, {"experience": -1},
            {"vacancies": 0}, {"deadline": today() - timedelta(days=1)}, {"deadline": "not-a-date"},
            {"required_skills": [" "]}, {"required_skills": ["x"] * 21}, {"salary_min": 10},
            {"salary_min": 20, "salary_max": 10, "currency": "INR", "salary_period": "MONTHLY"},
            {"salary_min": -5, "salary_max": 10, "currency": "INR", "salary_period": "MONTHLY"},
            {"salary_min": 0, "salary_max": 10, "currency": "₹", "salary_period": "MONTHLY"},
        ]:
            with self.subTest(fields=invalid):
                self.assertEqual(self.create(**invalid).status_code, 400)
        created = self.create(salary_min="0", salary_max="100", currency="inr", salary_period="MONTHLY")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["currency"], "INR")
        detail = reverse("my-job-detail", args=[created.data["id"]])
        self.assertEqual(self.client.patch(detail, {"salary_min": None}, format="json").status_code, 400)
        cleared = self.client.patch(
            detail, {"salary_min": None, "salary_max": None, "currency": "", "salary_period": ""}, format="json",
        )
        self.assertEqual(cleared.status_code, 200, cleared.data)
        self.assertIsNone(cleared.data["salary_min"])

    def test_public_search_filters_and_pagination(self):
        for _ in range(10):
            job = self.make_job()
            skill, _ = Skill.objects.get_or_create(key="react", defaults={"name": "React"})
            job.required_skills.add(skill)
        self.make_job(title="Support specialist", work_mode=Job.WorkMode.ONSITE)
        directory = reverse("job-list")
        filters = {
            "search": "interfaces", "company": self.company.slug, "location": "pu",
            "skill": "rEaCt", "work_mode": "HYBRID", "employment_type": "FULL_TIME", "experience": 2,
        }
        first = self.client.get(directory, filters)
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data["count"], 10)
        self.assertEqual(len(first.data["results"]), 9)
        self.assertEqual(len(self.client.get(directory, filters | {"page": 2}).data["results"]), 1)
        self.assertEqual(self.client.get(directory, filters | {"experience": 1}).data["count"], 0)
        self.assertEqual(self.client.get(directory, {"search": "React"}).data["count"], 10)
        self.assertEqual(self.client.get(directory, {"work_mode": "whatever"}).status_code, 400)
        self.assertNotIn("owner", first.data["results"][0]["company"])

    def test_public_visibility_bookmarks_and_recruiter_counts(self):
        available = self.make_job()
        private = [
            self.make_job(Job.Status.DRAFT), self.make_job(Job.Status.CLOSED),
            self.make_job(Job.Status.ARCHIVED), self.make_job(deadline=today() - timedelta(days=1)),
        ]
        for job in private:
            self.assertEqual(self.client.get(reverse("job-detail", args=[job.pk])).status_code, 404)
        detail = reverse("job-detail", args=[available.pk])
        self.assertNotIn("is_saved", self.client.get(detail).data)
        saved = reverse("saved-job-detail", args=[available.pk])
        self.assertEqual(self.client.put(saved).status_code, 401)
        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.client.put(saved).status_code, 403)
        self.assertEqual(self.client.get(reverse("my-job-counts")).data["open"], 1)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.put(saved).status_code, 204)
        self.assertEqual(self.client.put(saved).status_code, 204)
        self.assertEqual(SavedJob.objects.count(), 1)
        self.assertTrue(self.client.get(detail).data["is_saved"])
        self.assertEqual(self.client.get(reverse("saved-job-list")).data["count"], 1)
        self.company.is_active = False
        self.company.save()
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.client.get(reverse("job-list")).data["count"], 0)
        self.assertEqual(self.client.get(reverse("saved-job-list")).data["count"], 0)
        self.assertTrue(SavedJob.objects.exists())
        self.assertEqual(self.client.delete(saved).status_code, 204)
        self.assertFalse(SavedJob.objects.exists())

        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.create().status_code, 400)
        self.assertEqual(self.client.get(reverse("my-job-counts")).data["open"], 0)
        archived = self.client.get(reverse("my-job-detail", args=[available.pk]))
        self.assertEqual(archived.data["status_options"], [])
        self.assertEqual(self.client.patch(reverse("my-job-detail", args=[available.pk]), {"title": "x"}).status_code, 409)
        self.assertEqual(self.transition(available, "CLOSED").status_code, 409)
        self.assertEqual(self.client.delete(reverse("company-permanent-delete", args=[self.company.slug])).status_code, 409)
        with self.assertRaises(ProtectedError):
            self.company.delete()
