from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User, UserProfile
from applications.models import Application
from companies.models import Company
from freelancing.models import Project, Proposal
from jobs.models import Job

from .models import Skill


class SkillMatchingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("member@example.test", first_name="Member")
        cls.other = User.objects.create_user("other@example.test")
        cls.recruiter = User.objects.create_user("owner@example.test", role=User.Role.RECRUITER)
        cls.other_recruiter = User.objects.create_user("other-owner@example.test", role=User.Role.RECRUITER)
        cls.company = Company.objects.create(owner=cls.recruiter, name="North Studio", industry="Design", location="Pune")
        cls.python, cls.react, cls.design = [
            Skill.objects.create(name=name) for name in ("Python", "React", "Interaction Design")
        ]
        cls.profile = UserProfile.objects.create(
            user=cls.member, bio="Private bio", preferred_location="Private preference", experience_years=7,
        )
        cls.profile.skills.set([cls.python, cls.react])
        cls.published_at = timezone.now()
        cls.deadline = timezone.localdate()

    def authenticate(self, account):
        self.client.force_authenticate(User.objects.get(pk=account.pk) if account else None)

    def job(self, skills=(), **fields):
        values = {
            "company": self.company, "title": "Design engineer", "deadline": self.deadline,
            "work_mode": Job.WorkMode.REMOTE, "employment_type": Job.EmploymentType.FULL_TIME,
            "status": Job.Status.PUBLISHED, "published_at": self.published_at,
        }
        job = Job.objects.create(**(values | fields))
        job.required_skills.set(skills)
        return job

    def project(self, skills=(), **fields):
        values = {
            "owner": self.recruiter, "title": "Design a workspace", "description": "Design a new workspace",
            "category": "Design", "budget_min": 100, "budget_max": 300, "currency": "USD", "delivery_days": 10,
            "status": Project.Status.OPEN, "opened_at": self.published_at, "proposal_deadline": self.deadline,
        }
        project = Project.objects.create(**(values | fields))
        project.required_skills.set(skills)
        return project

    def propose(self, project, applicant):
        return Proposal.objects.create(project=project, applicant=applicant, bid_amount=200, duration_days=9)

    def results(self, endpoint, query=None):
        response = self.client.get(reverse(endpoint), query or {})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("no-store", response["Cache-Control"])
        return response.data["results"]

    def test_catalog_reuses_normalized_shared_skill_and_rejects_invalid_names(self):
        self.authenticate(self.member)
        url = reverse("skill-catalog")
        first = self.client.post(url, {"name": "  Straße   design "}, format="json")
        duplicate = self.client.post(url, {"name": "STRASSE DESIGN"}, format="json")
        self.assertEqual((first.status_code, duplicate.status_code), (201, 200))
        self.assertEqual(first.data, duplicate.data)
        self.assertEqual(first.data["name"], "Straße design")
        self.assertEqual(self.results("skill-catalog", {"search": " STRASSE  DE "}), [first.data])
        self.assertEqual(Skill.objects.count(), 4)
        for name in ("  ", 42, "x" * 61, "\x00"):
            self.assertEqual(self.client.post(url, {"name": name}, format="json").status_code, 400)

    def test_member_can_change_preferences_select_and_remove_shared_skills(self):
        self.authenticate(self.member)
        url = reverse("auth_me")
        update = {
            "experience_years": 0, "preferred_location": "  Pune ", "preferred_work_mode": "HYBRID",
            "skill_ids": [self.design.pk, self.design.pk, self.python.pk],
        }
        self.assertEqual(self.client.patch(url, update, format="json").status_code, 200)
        self.authenticate(self.member)
        profile = self.client.get(url).data
        self.assertEqual(profile["experience_years"], 0)
        self.assertEqual(profile["preferred_location"], "Pune")
        self.assertEqual(profile["preferred_work_mode"], "HYBRID")
        self.assertEqual({skill["id"] for skill in profile["skills"]}, {self.design.pk, self.python.pk})
        self.assertEqual(profile["bio"], "Private bio")
        invalid = (
            {"skill_ids": [2**50], "bio": "Unexpected change"}, {"experience_years": -1},
            {"experience_years": 81}, {"preferred_work_mode": "OFFICE"}, {"preferred_location": 4},
            {"skill_ids": [self.python.pk] * 51},
        )
        for fields in invalid:
            self.assertEqual(self.client.patch(url, fields, format="json").status_code, 400)
        cleared = self.client.patch(url, {"skill_ids": [], "experience_years": None}, format="json")
        self.assertEqual(cleared.data["skills"], [])
        self.assertIsNone(cleared.data["experience_years"])
        self.assertEqual(cleared.data["bio"], "Private bio")
        self.assertEqual(Skill.objects.count(), 3)
        self.authenticate(self.other)
        self.assertEqual(self.client.get(url).data["skills"], [])

    def test_only_members_can_use_catalog_preferences_and_recommendations(self):
        for account, status in ((None, 401), (self.recruiter, 403)):
            self.authenticate(account)
            for endpoint in ("skill-catalog", "recommended-jobs", "recommended-projects"):
                self.assertEqual(self.client.get(reverse(endpoint)).status_code, status)
            self.assertEqual(self.client.post(reverse("skill-catalog"), {"name": "Testing"}).status_code, status)
        profile = self.client.get(reverse("auth_me")).data
        self.assertNotIn("skills", profile)
        self.assertEqual(self.client.patch(reverse("auth_me"), {"skill_ids": [self.python.pk]}, format="json").status_code, 400)

    def test_detail_match_uses_unique_ids_and_omits_unrelated_profile_information(self):
        job = self.job([self.python, self.python, self.design])
        project = self.project([self.react, self.design])
        for endpoint, listing, matched in (
            ("job-detail", job, self.python), ("project-detail", project, self.react),
        ):
            url = reverse(endpoint, args=[listing.pk])
            for account in (None, self.recruiter):
                self.authenticate(account)
                self.assertNotIn("skill_match", self.client.get(url).data)
            self.authenticate(self.member)
            self.assertEqual(self.client.get(url).data["skill_match"], {
                "match_percentage": 50.0,
                "matched_skills": [{"id": matched.pk, "name": matched.name}],
                "missing_skills": [{"id": self.design.pk, "name": self.design.name}],
            })

    def test_ranking_is_paginated_and_breaks_ties_by_publication_then_id(self):
        self.authenticate(self.member)
        for endpoint, create, date_field in (
            ("recommended-jobs", self.job, "published_at"),
            ("recommended-projects", self.project, "opened_at"),
        ):
            perfect = create([self.python])
            old = create([self.python, self.react, self.design], **{date_field: self.published_at - timedelta(days=1)})
            tied = [create([self.python, self.react, self.design]) for _ in range(8)]
            unscored = create()
            no_overlap = create([self.design])
            first = self.results(endpoint)
            second = self.results(endpoint, {"page": 2})
            self.assertEqual([row["id"] for row in first], [perfect.pk] + [row.pk for row in reversed(tied)])
            self.assertEqual([row["id"] for row in second], [old.pk, no_overlap.pk, unscored.pk])
            self.assertEqual([row["skill_match"]["match_percentage"] for row in second], [66.67, 0.0, None])

    def test_empty_member_profile_scores_zero_for_required_skills_only(self):
        self.authenticate(self.other)
        for endpoint, create in (("recommended-jobs", self.job), ("recommended-projects", self.project)):
            scored, unscored = create([self.python]), create()
            first, second = self.results(endpoint)
            self.assertEqual([first["id"], second["id"]], [scored.pk, unscored.pk])
            self.assertEqual(first["skill_match"], {
                "match_percentage": 0.0, "matched_skills": [],
                "missing_skills": [{"id": self.python.pk, "name": self.python.name}],
            })
            self.assertEqual(second["skill_match"], {"match_percentage": None, "matched_skills": [], "missing_skills": []})

    def test_jobs_exclude_unavailable_self_owned_and_previously_applied_opportunities(self):
        self.authenticate(self.member)
        eligible = self.job()
        archived_company = Company.objects.create(owner=self.recruiter, name="Archive", is_active=False)
        member_company = Company.objects.create(owner=self.member, name="Old Company")
        self.job(company=archived_company)
        self.job(company=member_company)
        self.job(deadline=self.deadline - timedelta(days=1))
        for status in (Job.Status.DRAFT, Job.Status.CLOSED, Job.Status.ARCHIVED):
            self.job(status=status)
        Application.objects.create(job=self.job(), applicant=self.member, status=Application.Status.WITHDRAWN)
        Application.objects.create(job=eligible, applicant=self.other)
        self.assertEqual([row["id"] for row in self.results("recommended-jobs")], [eligible.pk])

    def test_projects_exclude_unavailable_self_owned_and_previously_bid_opportunities(self):
        self.authenticate(self.member)
        eligible = self.project()
        own = self.project(owner=self.member)
        self.assertNotIn("skill_match", self.client.get(reverse("project-detail", args=[own.pk])).data)
        self.project(proposal_deadline=self.deadline - timedelta(days=1))
        for status in set(Project.Status.values) - {Project.Status.OPEN}:
            self.project(status=status)
        self.propose(self.project(), self.member)
        self.propose(eligible, self.other)
        self.assertEqual([row["id"] for row in self.results("recommended-projects")], [eligible.pk])

    def test_existing_application_and_proposal_compatibility_is_owner_only(self):
        job = self.job([self.python, self.design])
        project = self.project([self.react, self.design], owner=self.other)
        Application.objects.create(job=job, applicant=self.member)
        self.propose(project, self.member)
        for endpoint, listing, owner, outsider, matched in (
            ("job-applicants", job, self.recruiter, self.other_recruiter, self.python),
            ("project-proposals", project, self.other, self.recruiter, self.react),
        ):
            url = reverse(endpoint, args=[listing.pk])
            for account, status in ((None, 401), (outsider, 404)):
                self.authenticate(account)
                self.assertEqual(self.client.get(url).status_code, status)
            self.authenticate(owner)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, response.data)
            row = response.data["results"][0]
            self.assertEqual(row["skill_match"], {
                "match_percentage": 50.0,
                "matched_skills": [{"id": matched.pk, "name": matched.name}],
                "missing_skills": [{"id": self.design.pk, "name": self.design.name}],
            })
            for field in ("profile", "experience_years", "preferred_location", "preferred_work_mode", "bio", "skills"):
                self.assertNotIn(field, row)
        self.authenticate(self.member)
        self.assertNotIn("skill_match", self.results("my-proposals")[0])

    def test_query_count_does_not_grow_with_page_size(self):
        job = self.job([self.python])
        project = self.project([self.python])
        Application.objects.create(job=job, applicant=self.member)
        self.propose(project, self.member)

        def count_queries(account, endpoint, args=()):
            self.authenticate(account)
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(reverse(endpoint, args=args))
                self.assertEqual(response.status_code, 200, response.data)
            return len(queries)

        cases = (
            (self.other, "recommended-jobs", ()), (self.other, "recommended-projects", ()),
            (self.recruiter, "job-applicants", (job.pk,)), (self.recruiter, "project-proposals", (project.pk,)),
        )
        UserProfile.objects.create(user=self.other).skills.add(self.python)
        baseline = [count_queries(*case) for case in cases]
        for index in range(7):
            candidate = User.objects.create_user(f"candidate-{index}@example.test")
            UserProfile.objects.create(user=candidate).skills.add(self.python)
            Application.objects.create(job=job, applicant=candidate)
            self.propose(project, candidate)
            self.job([self.python])
            self.project([self.python])
        self.assertEqual([count_queries(*case) for case in cases], baseline)
