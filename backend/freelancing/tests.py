from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.db import close_old_connections, connection, connections
from django.db.models import ProtectedError
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import User, UserProfile
from moderation.models import AuditLog
from reviews.models import Review
from skills.models import Skill

from .models import Contract, Project, Proposal, SavedProject, WorkSubmission


BASE = "/api/projects/"


def project_data(**overrides):
    return {
        "title": "Build a reporting dashboard",
        "description": "Build accessible project reports.",
        "category": "Development",
        "required_skills": ["React", "react", "Data    Visualization"],
        "budget_min": "500.00",
        "budget_max": "900.00",
        "currency": "usd",
        "proposal_deadline": timezone.localdate().isoformat(),
        "delivery_days": 21,
        **overrides,
    }


BID = {"bid_amount": "650.00", "duration_days": 15, "description": "I can deliver this in two milestones."}
DELIVERY = {"notes": "The dashboard is ready.", "delivery_links": ["https://example.com/delivery"]}


def account(username, role=User.Role.MEMBER):
    return User.objects.create_user(email=f"{username}@example.com", first_name=username, role=role)


class FreelancingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = account("client", User.Role.RECRUITER)
        cls.member = account("freelancer")
        cls.other = account("other")
        cls.project = Project.objects.create(
            owner=cls.owner, status=Project.Status.OPEN, opened_at=timezone.now(),
            **{k: v for k, v in project_data(currency="USD").items() if k != "required_skills"},
        )

    def sign_in(self, user=None):
        self.client.force_authenticate(user)

    def submit(self, user=None, project=None, **overrides):
        self.sign_in(user or self.member)
        return self.client.post(f"{BASE}{(project or self.project).pk}/proposals/", {**BID, **overrides}, format="json")

    def review(self, proposal_id, status, project=None):
        return self.client.post(
            f"{BASE}mine/{(project or self.project).pk}/proposals/{proposal_id}/status/", {"status": status}, format="json",
        )

    def set_status(self, project_id, status):
        return self.client.post(f"{BASE}mine/{project_id}/status/", {"status": status}, format="json")

    def award_project(self):
        proposal = self.submit()
        self.assertEqual(proposal.status_code, 201, proposal.data)
        self.sign_in(self.owner)
        award = self.review(proposal.data["id"], "ACCEPTED")
        self.assertEqual(award.status_code, 200, award.data)
        return award.data["contract_id"]

    def test_both_roles_create_without_companies_and_reuse_skills(self):
        react = Skill.objects.create(name="React")
        for user in (self.member, self.owner):
            self.sign_in(user)
            response = self.client.post(
                f"{BASE}mine/", project_data(owner=self.other.pk, status="COMPLETED"), format="json",
            )
            self.assertEqual(response.status_code, 201, response.data)
            project = Project.objects.get(pk=response.data["id"])
            self.assertEqual(project.owner, user)
            self.assertEqual(project.status, Project.Status.DRAFT)
            self.assertEqual(project.currency, "USD")
            self.assertTrue(project.required_skills.filter(pk=react.pk).exists())
            self.assertEqual(project.required_skills.count(), 2)
            self.assertIsNone(response.data["contract_id"])
        self.assertEqual(Skill.objects.count(), 2)

    def test_public_discovery_filters_pagination_and_deadline(self):
        self.project.required_skills.add(Skill.objects.create(name="React"))
        for index in range(10):
            Project.objects.create(
                owner=self.owner, status=Project.Status.OPEN, opened_at=timezone.now(),
                **{k: v for k, v in project_data(title=f"Other project {index}", currency="EUR").items()
                   if k != "required_skills"},
            )
        for status, deadline in [
            (Project.Status.DRAFT, timezone.localdate()),
            (Project.Status.OPEN, timezone.localdate() - timedelta(days=1)),
            (Project.Status.ARCHIVED, timezone.localdate()),
        ]:
            hidden = Project.objects.create(
                owner=self.owner, status=status,
                **{k: v for k, v in project_data(proposal_deadline=deadline, currency="USD").items()
                   if k != "required_skills"},
            )
            self.assertEqual(self.client.get(f"{BASE}{hidden.pk}/").status_code, 404)
        page = self.client.get(BASE, {"page": 2}).data
        self.assertEqual(page["count"], 11)
        self.assertEqual(len(page["results"]), 2)
        result = self.client.get(BASE, {
            "search": "reporting", "category": "development", "skill": "react", "currency": "usd", "min_budget": 800,
        }).data
        self.assertEqual([entry["id"] for entry in result["results"]], [self.project.pk])
        self.assertEqual(self.client.get(BASE, {"min_budget": 100}).status_code, 400)
        detail = self.client.get(f"{BASE}{self.project.pk}/").data
        self.assertNotIn("is_saved", detail)
        self.assertEqual(detail["owner"], {"name": "client"})

    def test_project_validation_ownership_and_transitions(self):
        path = f"{BASE}mine/{self.project.pk}/"
        self.assertEqual(self.client.get(path).status_code, 401)
        self.sign_in(self.other)
        self.assertEqual(self.client.patch(path, {"title": "Changed"}, format="json").status_code, 404)
        self.sign_in(self.owner)
        for payload in [
            {"title": "  "}, {"description": 46}, {"category": ""}, {"budget_min": "0.00"},
            {"budget_max": "499.00"}, {"currency": "US1"}, {"delivery_days": 0},
            {"proposal_deadline": (timezone.localdate() - timedelta(days=1)).isoformat()},
        ]:
            with self.subTest(payload=payload):
                response = self.client.post(f"{BASE}mine/", project_data(**payload), format="json")
                self.assertEqual(response.status_code, 400, response.data)
        created = self.client.post(f"{BASE}mine/", project_data(), format="json").data
        pk = created["id"]
        Project.objects.filter(pk=pk).update(proposal_deadline=timezone.localdate() - timedelta(days=1))
        self.assertEqual(self.set_status(pk, "OPEN").status_code, 409)
        self.assertEqual(self.client.patch(
            f"{BASE}mine/{pk}/", {"proposal_deadline": timezone.localdate().isoformat()}, format="json",
        ).status_code, 200)
        self.assertEqual(self.set_status(pk, "OPEN").status_code, 200)
        self.assertEqual(self.set_status(pk, "COMPLETED").status_code, 409)
        self.assertEqual(self.set_status(pk, "CANCELLED").status_code, 200)
        self.assertEqual(self.set_status(pk, "ARCHIVED").status_code, 200)
        self.assertEqual(self.set_status(pk, "OPEN").status_code, 409)
        self.assertEqual(self.client.get(f"{BASE}{pk}/").status_code, 404)
        self.assertEqual(self.client.delete(f"{BASE}mine/{pk}/").status_code, 405)

    def test_project_currency_choices_and_validation(self):
        choices = self.client.get(f"{BASE}currencies/")
        self.assertEqual(choices.status_code, 200)
        self.assertEqual(choices.data["default"], "INR")
        self.assertTrue({"INR", "USD", "EUR", "JPY"} <= set(choices.data["codes"]))
        self.assertNotIn("INN", choices.data["codes"])
        self.assertEqual(self.client.get(BASE, {"currency": "INN"}).status_code, 400)

        self.sign_in(self.owner)
        invalid = self.client.post(f"{BASE}mine/", project_data(currency="INN"), format="json")
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("currency", invalid.data)
        fields = project_data()
        del fields["currency"]
        created = self.client.post(f"{BASE}mine/", fields, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["currency"], "INR")

        path = f"{BASE}mine/{self.project.pk}/"
        Project.objects.filter(pk=self.project.pk).update(currency="INN")
        self.assertEqual(self.client.get(path).data["currency"], "INN")
        self.assertEqual(self.client.patch(path, {"currency": "INN"}, format="json").status_code, 400)
        corrected = self.client.patch(path, {"currency": "inr"}, format="json")
        self.assertEqual(corrected.status_code, 200)
        self.assertEqual(corrected.data["currency"], "INR")

    def test_proposal_permissions_deadlines_duplicates_and_input(self):
        path = f"{BASE}{self.project.pk}/proposals/"
        self.assertEqual(self.client.post(path, BID, format="json").status_code, 401)
        self.assertEqual(self.submit(self.owner).status_code, 403)
        Project.objects.filter(pk=self.project.pk).update(owner=self.member)
        self.assertEqual(self.submit().status_code, 403)
        Project.objects.filter(pk=self.project.pk).update(owner=self.owner)
        for changes in [{"bid_amount": "499.00"}, {"duration_days": 0}, {"description": "  "}]:
            self.assertEqual(self.submit(**changes).status_code, 400)
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(self.submit().status_code, 409)
        Project.objects.filter(pk=self.project.pk).update(proposal_deadline=timezone.localdate() - timedelta(days=1))
        self.assertEqual(self.submit(self.other).status_code, 404)

    def test_private_review_awards_single_contract_and_rejects_other_bids(self):
        first = self.submit().data["id"]
        other = self.submit(self.other).data["id"]
        self.assertEqual(self.client.get(f"{BASE}proposals/mine/").data["results"][0]["id"], other)
        self.assertEqual(self.client.get(f"{BASE}mine/{self.project.pk}/proposals/").status_code, 404)
        self.assertEqual(self.review(first, "ACCEPTED").status_code, 404)
        self.sign_in(self.owner)
        self.assertEqual(self.client.patch(
            f"{BASE}mine/{self.project.pk}/", {"currency": "EUR"}, format="json",
        ).status_code, 400)
        self.assertEqual(self.review(first, "SHORTLISTED").status_code, 200)
        self.assertEqual(self.review(first, "SUBMITTED").status_code, 409)
        response = self.review(first, "ACCEPTED")
        contract = Contract.objects.get(project=self.project)
        self.assertEqual(response.data["contract_id"], contract.pk)
        self.assertEqual(Proposal.objects.get(pk=other).status, "REJECTED")
        self.assertEqual(self.review(other, "ACCEPTED").status_code, 409)
        self.assertEqual(self.set_status(self.project.pk, "CANCELLED").status_code, 409)
        self.assertEqual(self.client.get(f"{BASE}{self.project.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"{BASE}mine/{self.project.pk}/").data["contract_id"], contract.pk)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["active_contracts"], 1)
        self.assertEqual(self.submit(self.other).status_code, 404)

    def test_cancellation_rejects_pending_bids_and_retains_history(self):
        proposal_id = self.submit().data["id"]
        self.sign_in(self.owner)
        self.assertEqual(self.set_status(self.project.pk, "CANCELLED").status_code, 200)
        self.assertEqual(self.set_status(self.project.pk, "ARCHIVED").status_code, 200)
        self.assertEqual(Proposal.objects.get(pk=proposal_id).status, "REJECTED")
        with self.assertRaises(ProtectedError):
            self.project.delete()

    def test_saved_projects_are_private_idempotent_and_follow_public_visibility(self):
        path = f"{BASE}saved/{self.project.pk}/"
        self.assertEqual(self.client.put(path).status_code, 401)
        self.sign_in(self.member)
        self.assertEqual(self.client.put(path).status_code, 204)
        self.assertEqual(self.client.put(path).status_code, 204)
        self.assertEqual(SavedProject.objects.filter(user=self.member).count(), 1)
        self.assertTrue(self.client.get(f"{BASE}{self.project.pk}/").data["is_saved"])
        self.assertEqual(self.client.get(f"{BASE}saved/").data["count"], 1)
        self.sign_in(self.owner)
        self.assertEqual(self.client.get(f"{BASE}saved/").data["count"], 0)
        self.assertEqual(self.set_status(self.project.pk, "CANCELLED").status_code, 200)
        self.sign_in(self.member)
        self.assertEqual(self.client.get(f"{BASE}saved/").data["count"], 0)
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertFalse(SavedProject.objects.exists())

    def test_contract_participants_only_and_https_validation(self):
        contract_id = self.award_project()
        base = f"{BASE}contracts/{contract_id}/"
        path = f"{base}submissions/"
        self.sign_in()
        self.assertEqual(self.client.get(base).status_code, 401)
        self.sign_in(self.other)
        self.assertEqual(self.client.get(f"{BASE}contracts/").data["count"], 0)
        self.assertEqual(self.client.get(base).status_code, 404)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.post(path, DELIVERY, format="json").status_code, 404)
        self.sign_in(self.owner)
        self.assertTrue(self.client.get(base).data["is_owner"])
        self.assertEqual(self.client.post(path, DELIVERY, format="json").status_code, 403)
        self.sign_in(self.member)
        self.assertFalse(self.client.get(base).data["is_owner"])
        for urls in [[], ["javascript:alert(1)"], ["ftp://example.com/work"], ["https://user:pass@example.com"]]:
            self.assertEqual(self.client.post(path, {**DELIVERY, "delivery_links": urls}, format="json").status_code, 400)
        self.assertEqual(self.client.post(path, DELIVERY, format="json").status_code, 201)

    def test_revision_resubmission_completion_and_immutable_history(self):
        contract_id = self.award_project()
        path = f"{BASE}contracts/{contract_id}/submissions/"
        self.sign_in(self.member)
        initial = self.client.post(path, DELIVERY, format="json").data["id"]
        self.assertEqual(self.client.post(path, DELIVERY, format="json").status_code, 409)
        first_review = f"{path}{initial}/review/"
        self.assertEqual(self.client.post(first_review, {"status": "APPROVED"}, format="json").status_code, 403)
        self.sign_in(self.owner)
        self.assertEqual(self.client.post(first_review, {"status": "REVISION_REQUESTED"}, format="json").status_code, 400)
        revision = self.client.post(
            first_review, {"status": "REVISION_REQUESTED", "revision_notes": "Add a download control."}, format="json",
        )
        self.assertEqual(revision.status_code, 200)
        self.assertEqual(self.client.post(first_review, {"status": "APPROVED"}, format="json").status_code, 409)
        self.sign_in(self.member)
        final = self.client.post(path, {**DELIVERY, "notes": "Added the download control."}, format="json").data["id"]
        self.sign_in(self.owner)
        self.assertEqual(self.client.post(f"{path}{final}/review/", {"status": "APPROVED"}, format="json").status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["active_contracts"], 0)
        self.assertEqual(self.set_status(self.project.pk, "ARCHIVED").status_code, 200)
        self.sign_in(self.member)
        self.assertEqual(self.client.post(path, DELIVERY, format="json").status_code, 409)
        history = self.client.get(path)
        self.assertIn("no-store", history["Cache-Control"])
        self.assertEqual([row["status"] for row in history.data["results"]], ["APPROVED", "REVISION_REQUESTED"])
        self.assertEqual(history.data["results"][1]["revision_notes"], "Add a download control.")
        contract = Contract.objects.get(pk=contract_id)
        self.assertEqual(contract.status, Contract.Status.COMPLETED)
        self.assertEqual(contract.project.status, Project.Status.ARCHIVED)
        for record in (contract, contract.proposal, contract.project):
            with self.assertRaises(ProtectedError):
                record.delete()
        self.assertEqual(WorkSubmission.objects.count(), 2)


def archived_project(owner, **overrides):
    fields = project_data(currency="USD", **overrides)
    fields.pop("required_skills")
    return Project.objects.create(owner=owner, status=Project.Status.ARCHIVED, **fields)


class ProjectRestorationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = account("restore-owner", User.Role.RECRUITER)
        cls.bidder = account("restore-bidder")

    def restore(self, project):
        return self.client.post(f"{BASE}mine/{project.pk}/restore/")

    def transition(self, project, status):
        return self.client.post(f"{BASE}mine/{project.pk}/status/", {"status": status}, format="json")

    def test_owner_restores_new_draft_then_publishes_explicitly(self):
        self.client.force_authenticate(self.owner)
        created = self.client.post(f"{BASE}mine/", project_data(), format="json")
        project = Project.objects.get(pk=created.data["id"])
        self.assertEqual(self.transition(project, "ARCHIVED").status_code, 200)
        project.refresh_from_db()
        self.assertEqual(project.archived_from_status, "DRAFT")
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
        self.assertEqual(self.transition(project, "OPEN").status_code, 409)
        result = self.restore(project)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["status"], "DRAFT")
        self.assertEqual(result.data["status_options"], ["OPEN", "ARCHIVED"])
        self.assertEqual(self.client.get(BASE).data["count"], 0)
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
        self.assertEqual(self.restore(project).status_code, 409)
        project.refresh_from_db()
        self.assertIsNone(project.archived_from_status)
        self.assertIsNone(project.opened_at)
        self.assertEqual(self.transition(project, "OPEN").status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 200)

    def test_only_an_authenticated_owner_can_restore(self):
        project = archived_project(self.bidder)
        self.assertEqual(self.restore(project).status_code, 401)
        self.owner.is_staff = True
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.restore(project).status_code, 404)
        self.client.force_authenticate(self.bidder)
        self.assertEqual(self.restore(project).data["status"], "DRAFT")

    def test_legacy_without_history_restores_to_private_draft_even_if_previously_opened(self):
        project = archived_project(self.owner, opened_at=timezone.now(), is_moderated=True)
        self.client.force_authenticate(self.owner)
        result = self.restore(project)
        self.assertEqual(result.data["status"], "DRAFT")
        self.assertTrue(result.data["is_moderated"])
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
        self.assertEqual(self.transition(project, "OPEN").status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)

    def test_new_cancellation_with_no_bids_restores_to_cancelled(self):
        project = archived_project(self.owner)
        Project.objects.filter(pk=project.pk).update(status=Project.Status.OPEN)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.transition(project, "CANCELLED").status_code, 200)
        self.assertEqual(self.transition(project, "ARCHIVED").status_code, 200)
        project.refresh_from_db()
        self.assertEqual(project.archived_from_status, "CANCELLED")
        result = self.restore(project)
        self.assertEqual(result.data["status"], "CANCELLED")
        self.assertEqual(result.data["status_options"], ["OPEN", "ARCHIVED"])

    def test_legacy_closed_bids_restore_to_cancelled_without_reactivation(self):
        project = archived_project(self.owner)
        proposal = Proposal.objects.create(project=project, applicant=self.bidder, status="REJECTED", **BID)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.restore(project).data["status"], "CANCELLED")
        self.assertEqual(self.transition(project, "OPEN").status_code, 200)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, "REJECTED")
        self.assertEqual(proposal.review_options(), [])

    def test_new_and_legacy_completed_restoration_preserve_contract_delivery_and_review(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                project = archived_project(self.owner, is_moderated=True)
                proposal = Proposal.objects.create(project=project, applicant=self.bidder, status="ACCEPTED", **BID)
                completed_at = timezone.now()
                contract = Contract.objects.create(
                    project=project, proposal=proposal, status="COMPLETED", completed_at=completed_at,
                )
                submission = contract.submissions.create(status="APPROVED", reviewed_at=completed_at, **DELIVERY)
                review = Review.objects.create(
                    contract=contract, reviewer=self.owner, recipient=self.bidder, rating=5, feedback="Delivery approved.",
                )
                self.client.force_authenticate(self.owner)
                if not legacy:
                    Project.objects.filter(pk=project.pk).update(status="COMPLETED")
                    self.assertEqual(self.transition(project, "ARCHIVED").status_code, 200)
                    project.refresh_from_db()
                    self.assertEqual(project.archived_from_status, "COMPLETED")
                result = self.restore(project)
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.data["status"], "COMPLETED")
                self.assertEqual(result.data["status_options"], ["ARCHIVED"])
                self.assertTrue(result.data["is_moderated"])
                self.assertEqual(result.data["contract_id"], contract.pk)
                self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
                contract.refresh_from_db()
                self.assertEqual((contract.status, contract.completed_at), ("COMPLETED", completed_at))
                proposal.refresh_from_db()
                self.assertEqual(proposal.status, "ACCEPTED")
                self.assertEqual(contract.reviews.get().pk, review.pk)
                self.assertEqual(contract.submissions.get().pk, submission.pk)
                self.client.force_authenticate(self.bidder)
                self.assertEqual(self.client.post(
                    f"{BASE}contracts/{contract.pk}/submissions/", DELIVERY, format="json",
                ).status_code, 409)

    def test_unsafe_history_or_archive_metadata_returns_conflict_without_changes(self):
        self.client.force_authenticate(self.owner)
        for bid_status, contract_status, previous, detail in [
            ("SUBMITTED", None, None, "unresolved bids"),
            ("ACCEPTED", None, None, "award without a contract"),
            ("ACCEPTED", "ACTIVE", "COMPLETED", "unfinished contract"),
            ("REJECTED", "COMPLETED", None, "history disagree"),
            (None, None, "OPEN", "recorded archive status"),
            (None, None, "COMPLETED", "recorded archive status"),
        ]:
            with self.subTest(bid_status=bid_status, contract_status=contract_status, previous=previous):
                project = archived_project(self.owner, archived_from_status=previous)
                if bid_status:
                    proposal = Proposal.objects.create(project=project, applicant=self.bidder, status=bid_status, **BID)
                if contract_status:
                    Contract.objects.create(project=project, proposal=proposal, status=contract_status)
                result = self.restore(project)
                self.assertEqual(result.status_code, 409)
                self.assertIn(detail, result.data["detail"])
                project.refresh_from_db()
                self.assertEqual((project.status, project.archived_from_status), ("ARCHIVED", previous))

    def test_status_counts_include_zeroes_and_keep_open_deadline_count_compatible(self):
        legacy = archived_project(self.owner)
        for status in ["OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED"]:
            project = archived_project(self.owner)
            Project.objects.filter(pk=project.pk).update(
                status=status, proposal_deadline=timezone.localdate() - timedelta(days=1),
            )
        archived_project(self.bidder)
        self.client.force_authenticate(self.owner)
        path = f"{BASE}mine/counts/"
        counts = self.client.get(path).data
        self.assertEqual(counts["projects"], 5)
        self.assertEqual(counts["open_projects"], 0)
        self.assertEqual(counts["status_counts"], {
            "DRAFT": 0, "OPEN": 1, "IN_PROGRESS": 1, "COMPLETED": 1, "CANCELLED": 1, "ARCHIVED": 1,
        })
        self.assertEqual(self.client.get(f"{BASE}mine/", {"status": "ARCHIVED"}).data["count"], 1)
        self.assertEqual(self.restore(legacy).status_code, 200)
        counts = self.client.get(path).data
        self.assertEqual((counts["status_counts"]["DRAFT"], counts["status_counts"]["ARCHIVED"]), (1, 0))
        self.assertEqual(self.client.get(f"{BASE}mine/", {"status": "ARCHIVED"}).data["count"], 0)

    def test_archived_management_pages_have_stable_order(self):
        projects = [archived_project(self.owner) for _ in range(10)]
        self.client.force_authenticate(self.owner)
        first = self.client.get(f"{BASE}mine/", {"status": "ARCHIVED"}).data
        second = self.client.get(f"{BASE}mine/", {"status": "ARCHIVED", "page": 2}).data
        self.assertEqual([row["id"] for row in first["results"] + second["results"]],
                         [project.pk for project in reversed(projects)])


class ProjectReopeningTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = account("reopen-owner")
        cls.recruiter = account("reopen-recruiter", User.Role.RECRUITER)
        cls.bidder = account("reopen-bidder")
        cls.other = account("reopen-other")
        cls.today = timezone.localdate()
        cls.yesterday = cls.today - timedelta(days=1)
        cls.tomorrow = cls.today + timedelta(days=1)

    def project(self, status="CANCELLED", owner=None, **overrides):
        fields = project_data(currency="USD", **overrides)
        fields.pop("required_skills")
        return Project.objects.create(
            owner=owner or self.owner, status=status, opened_at=timezone.now() - timedelta(days=2), **fields,
        )

    def reopen(self, project, **fields):
        return self.client.post(f"{BASE}mine/{project.pk}/status/", {"status": "OPEN", **fields}, format="json")

    def test_both_owner_roles_can_reopen_and_see_refreshed_counts(self):
        for owner in (self.owner, self.recruiter):
            with self.subTest(role=owner.role):
                project = self.project(owner=owner)
                self.project("OPEN", owner)
                self.client.force_authenticate(owner)
                self.assertEqual(self.client.get(f"{BASE}mine/{project.pk}/").data["status_options"], ["OPEN", "ARCHIVED"])
                response = self.reopen(project, proposal_deadline=self.tomorrow.isoformat())
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["proposal_deadline"], self.tomorrow.isoformat())
                self.assertEqual(response.data["status_options"], ["CANCELLED"])
                self.assertEqual(self.client.get(f"{BASE}mine/", {"status": "OPEN"}).data["results"][0]["id"], project.pk)
                counts = self.client.get(f"{BASE}mine/counts/").data
                self.assertEqual(counts["open_projects"], 2)
                self.assertEqual((counts["status_counts"]["CANCELLED"], counts["status_counts"]["OPEN"]), (0, 2))

    def test_expired_open_requires_deadline_and_preserves_unfinished_proposals(self):
        project = self.project("OPEN", proposal_deadline=self.yesterday)
        proposal = Proposal.objects.create(project=project, applicant=self.bidder, status="SHORTLISTED", **BID)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f"{BASE}mine/{project.pk}/").data["status_options"], ["OPEN", "CANCELLED"])
        self.assertEqual(self.reopen(project).status_code, 409)
        self.assertEqual(self.client.patch(f"{BASE}mine/{project.pk}/", {
            "proposal_deadline": self.tomorrow.isoformat(),
        }, format="json").status_code, 409)
        self.assertEqual(self.client.patch(f"{BASE}mine/{project.pk}/", {"title": "New title"}, format="json").status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["open_projects"], 0)
        self.assertEqual(self.reopen(project, proposal_deadline=self.today.isoformat()).status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["open_projects"], 1)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, "SHORTLISTED")

    def test_deadline_and_publication_validation_leave_all_fields_unchanged(self):
        project = self.project(proposal_deadline=self.yesterday)
        self.client.force_authenticate(self.owner)
        original = Project.objects.filter(pk=project.pk).values().get()
        for deadline in (None, "", "2030-02-30", self.yesterday.isoformat()):
            with self.subTest(deadline=deadline):
                response = self.reopen(project, proposal_deadline=deadline)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn("proposal_deadline", response.data)
                self.assertEqual(Project.objects.filter(pk=project.pk).values().get(), original)
        Project.objects.filter(pk=project.pk).update(description=" ", currency="123")
        original = Project.objects.filter(pk=project.pk).values().get()
        response = self.reopen(project, proposal_deadline=self.tomorrow.isoformat())
        self.assertEqual(response.status_code, 400)
        self.assertIn("description", response.data)
        self.assertIn("currency", response.data)
        self.assertEqual(Project.objects.filter(pk=project.pk).values().get(), original)

    def test_unauthenticated_and_nonowner_requests_cannot_reopen(self):
        project = self.project()
        fields = {"proposal_deadline": self.tomorrow.isoformat(), "owner": self.other.pk}
        self.assertEqual(self.reopen(project, **fields).status_code, 401)
        self.other.is_staff = True
        self.client.force_authenticate(self.other)
        self.assertEqual(self.reopen(project, **fields).status_code, 404)
        project.refresh_from_db()
        self.assertEqual(project.status, "CANCELLED")

    def test_blocks_existing_contracts_and_unsupported_statuses(self):
        self.client.force_authenticate(self.owner)
        for status in ("COMPLETED", "IN_PROGRESS", "ARCHIVED", "OPEN"):
            with self.subTest(status=status):
                project = self.project(status)
                self.assertEqual(self.reopen(project, proposal_deadline=self.tomorrow.isoformat()).status_code, 409)
        for status in ("ACTIVE", "COMPLETED"):
            with self.subTest(contract_status=status):
                project = self.project()
                proposal = Proposal.objects.create(project=project, applicant=self.bidder, status="ACCEPTED", **BID)
                self.assertEqual(self.reopen(project).status_code, 409)
                contract = Contract.objects.create(project=project, proposal=proposal, status=status)
                response = self.reopen(project, proposal_deadline=self.tomorrow.isoformat())
                self.assertEqual(response.status_code, 409)
                self.assertIn("with a contract", response.data["detail"])
                contract.refresh_from_db()
                self.assertEqual(contract.status, status)

    def test_staff_hidden_and_staff_cancelled_projects_cannot_reopen(self):
        self.client.force_authenticate(self.owner)
        for status in ("CANCELLED", "OPEN"):
            project = self.project(status, is_moderated=True, proposal_deadline=self.yesterday)
            response = self.reopen(project, proposal_deadline=self.tomorrow.isoformat(), is_moderated=False)
            self.assertEqual(response.status_code, 409)
            self.assertIn("staff moderation", response.data["detail"])
            self.assertNotIn("OPEN", self.client.get(f"{BASE}mine/{project.pk}/").data["status_options"])
            project.refresh_from_db()
            self.assertTrue(project.is_moderated)
            self.assertEqual(project.proposal_deadline, self.yesterday)
            self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
        project = self.project()
        AuditLog.objects.create(
            actor=self.recruiter, target_kind="project", target_id=project.pk, action="listing_status",
            reason="Staff removed this project.", before={"status": "OPEN"}, after={"status": "CANCELLED"},
        )
        self.assertNotIn("OPEN", self.client.get(f"{BASE}mine/{project.pk}/").data["status_options"])
        response = self.reopen(project)
        self.assertEqual(response.status_code, 409)
        self.assertIn("cancelled by staff", response.data["detail"])

    def test_reopened_projects_return_to_directory_bookmarks_and_eligible_recommendations(self):
        project = self.project()
        skill = Skill.objects.create(name="Accessibility")
        project.required_skills.add(skill)
        for member in (self.bidder, self.other):
            UserProfile.objects.create(user=member).skills.add(skill)
            SavedProject.objects.create(project=project, user=member)
        rejected = Proposal.objects.create(project=project, applicant=self.bidder, status="REJECTED", **BID)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(BASE).data["count"], 0)
        self.assertEqual(self.client.get(f"{BASE}saved/").data["count"], 0)
        self.assertEqual(self.client.get(f"{BASE}recommended/").data["count"], 0)
        self.client.force_authenticate(self.owner)
        result = self.reopen(project, budget_min="1.00", budget_max="2.00", currency="EUR")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual((result.data["budget_min"], result.data["budget_max"], result.data["currency"]),
                         ("500.00", "900.00", "USD"))
        self.assertEqual(self.client.patch(f"{BASE}mine/{project.pk}/", {"currency": "EUR"}, format="json").status_code, 400)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(BASE).data["results"][0]["id"], project.pk)
        self.client.force_authenticate(self.bidder)
        self.assertEqual(self.client.get(f"{BASE}saved/").data["results"][0]["id"], project.pk)
        self.assertEqual(self.client.get(f"{BASE}recommended/").data["count"], 0)
        self.assertEqual(self.client.post(f"{BASE}{project.pk}/proposals/", BID, format="json").status_code, 409)
        rejected.refresh_from_db()
        self.assertEqual(rejected.status, "REJECTED")
        self.client.force_authenticate(self.other)
        recommendation = self.client.get(f"{BASE}recommended/").data["results"][0]
        self.assertEqual(recommendation["id"], project.pk)
        self.assertEqual(recommendation["skill_match"]["match_percentage"], 100)
        self.assertEqual(self.client.post(f"{BASE}{project.pk}/proposals/", BID, format="json").status_code, 201)


class ConcurrentReopeningTests(TransactionTestCase):
    def test_concurrent_attempts_commit_only_the_winning_deadline(self):
        self.assertEqual(connection.vendor, "postgresql")
        owner = account("reopen-race")
        project = archived_project(owner)
        Project.objects.filter(pk=project.pk).update(status="CANCELLED")
        barrier = Barrier(2)
        deadlines = [(timezone.localdate() + timedelta(days=days)).isoformat() for days in (2, 5)]

        def reopen(deadline):
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(owner)
                barrier.wait(timeout=10)
                response = client.post(
                    f"{BASE}mine/{project.pk}/status/", {"status": "OPEN", "proposal_deadline": deadline}, format="json",
                )
                return response.status_code, deadline
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = sorted(workers.map(reopen, deadlines, timeout=20))
        self.assertEqual([status for status, _ in results], [200, 409])
        project.refresh_from_db()
        self.assertEqual(project.status, "OPEN")
        self.assertEqual(project.proposal_deadline.isoformat(), results[0][1])


class ConcurrentAcceptanceTests(TransactionTestCase):
    def test_two_concurrent_awards_create_exactly_one_contract(self):
        self.assertEqual(connection.vendor, "postgresql")
        owner = account("owner", User.Role.RECRUITER)
        project = Project.objects.create(
            owner=owner, status=Project.Status.OPEN,
            **{k: v for k, v in project_data(currency="USD").items() if k != "required_skills"},
        )
        proposals = [
            Proposal.objects.create(project=project, applicant=account(name), **BID)
            for name in ("candidate1", "candidate2")
        ]
        barrier = Barrier(2)

        def accept(proposal):
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(owner)
                barrier.wait(timeout=10)
                return client.post(
                    f"{BASE}mine/{project.pk}/proposals/{proposal.pk}/status/", {"status": "ACCEPTED"}, format="json",
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            statuses = list(workers.map(accept, proposals, timeout=20))
        self.assertEqual(sorted(statuses), [200, 409])
        self.assertEqual(Contract.objects.filter(project=project).count(), 1)
        self.assertEqual(project.proposals.filter(status=Proposal.Status.ACCEPTED).count(), 1)
        self.assertEqual(project.proposals.filter(status=Proposal.Status.REJECTED).count(), 1)
        project.refresh_from_db()
        self.assertEqual(project.status, Project.Status.IN_PROGRESS)


class ConcurrentRestorationTests(TransactionTestCase):
    def test_simultaneous_restores_only_succeed_once(self):
        owner = account("restore-race")
        project = archived_project(owner, archived_from_status="DRAFT")
        path = f"{BASE}mine/{project.pk}/restore/"
        barrier = Barrier(2)

        def restore():
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(owner)
                barrier.wait(timeout=10)
                return client.post(path).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = workers.submit(restore), workers.submit(restore)
            self.assertEqual(sorted([first.result(timeout=20), second.result(timeout=20)]), [200, 409])
        project.refresh_from_db()
        self.assertEqual(project.status, "DRAFT")
