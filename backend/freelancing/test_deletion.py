from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import IntegrityError, close_old_connections, connection, connections, transaction
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from messaging.models import Conversation, Message
from moderation.models import AuditLog, Report
from reviews.models import Review
from skills.models import Skill

from .models import Contract, Project, Proposal, SavedProject
from .tests import BASE, BID, DELIVERY, account, project_data


def new_project(owner, status="OPEN", **overrides):
    fields = project_data(currency="USD")
    fields.pop("required_skills")
    return Project.objects.create(owner=owner, status=status, opened_at=timezone.now(), **(fields | overrides))


def delete_url(project):
    return f"{BASE}mine/{project.pk}/delete/"


def delete_body(project, mode="permanent"):
    return {"title": project.title, "mode": mode}


class ProjectDeletionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = account("delete-owner")
        cls.recruiter = account("delete-recruiter", User.Role.RECRUITER)
        cls.bidder = account("delete-bidder")
        cls.staff = User.objects.create_superuser("delete-staff@example.test", password=None)

    def delete(self, project, mode="permanent", **fields):
        return self.client.delete(delete_url(project), delete_body(project, mode) | fields, format="json")

    def project_detail(self, project):
        return self.client.get(f"{BASE}mine/{project.pk}/")

    def test_authentication_and_exact_case_sensitive_title_confirmation(self):
        project = new_project(self.owner, "DRAFT")
        self.assertEqual(self.delete(project).status_code, 401)
        for nonowner in (self.recruiter, self.staff):
            self.client.force_authenticate(nonowner)
            self.assertEqual(self.delete(project).status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.delete(delete_url(project)).status_code, 400)
        for invalid in ("", project.title.upper(), project.title + " ", 1):
            with self.subTest(title=invalid):
                response = self.delete(project, title=invalid)
                self.assertEqual(response.status_code, 400)
                self.assertIn("title", response.data)
        self.assertTrue(Project.objects.filter(pk=project.pk, deleted_at__isnull=True).exists())

    def test_both_roles_permanently_delete_history_free_projects_and_clean_bookmarks(self):
        skill = Skill.objects.create(name="Accessible Design")
        for status, owner in (("DRAFT", self.owner), ("OPEN", self.recruiter),
                              ("CANCELLED", self.recruiter), ("ARCHIVED", self.owner)):
            with self.subTest(status=status, role=owner.role):
                project = new_project(owner, status)
                project.required_skills.add(skill)
                SavedProject.objects.create(project=project, user=self.bidder)
                self.client.force_authenticate(owner)
                self.assertEqual(self.project_detail(project).data["deletion"], {"mode": "permanent", "reason": None})
                result = self.delete(project)
                self.assertEqual(result.status_code, 200, result.data)
                self.assertEqual(result.data, {"mode": "permanent"})
                self.assertFalse(Project.objects.filter(pk=project.pk).exists())
                self.assertFalse(SavedProject.objects.filter(project_id=project.pk).exists())
                self.assertFalse(Project.required_skills.through.objects.filter(project_id=project.pk).exists())
                self.assertEqual(self.delete(project).status_code, 404)
                self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["projects"], 0)
        self.assertTrue(Skill.objects.filter(pk=skill.pk).exists())

    def test_open_project_with_even_rejected_bids_requires_cancellation(self):
        project = new_project(self.owner)
        proposal = Proposal.objects.create(project=project, applicant=self.bidder, status="REJECTED", **BID)
        self.client.force_authenticate(self.owner)
        self.assertIn("Cancel this project", self.project_detail(project).data["deletion"]["reason"])
        self.assertEqual(self.delete(project, "soft").status_code, 409)
        cancel = self.client.post(f"{BASE}mine/{project.pk}/status/", {"status": "CANCELLED"}, format="json")
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(cancel.data["deletion"]["mode"], "soft")
        self.assertEqual(self.delete(project).status_code, 409)
        self.assertEqual(self.delete(project, "soft").status_code, 200)
        project.refresh_from_db()
        proposal.refresh_from_db()
        self.assertIsNotNone(project.deleted_at)
        self.assertEqual(proposal.status, "REJECTED")
        history = self.client.get(f"{BASE}mine/{project.pk}/proposals/").data["results"]
        self.assertEqual([(row["id"], row["review_options"]) for row in history], [(proposal.pk, [])])
        self.client.force_authenticate(self.bidder)
        self.assertEqual(self.client.get(f"{BASE}proposals/mine/").data["count"], 1)
        self.assertEqual(self.client.get(f"{BASE}mine/{project.pk}/proposals/").status_code, 404)

    def test_blocks_unresolved_bids_and_active_contracts(self):
        self.client.force_authenticate(self.owner)
        for status in ("SUBMITTED", "SHORTLISTED", "ACCEPTED"):
            project = new_project(self.owner, "ARCHIVED")
            Proposal.objects.create(project=project, applicant=self.bidder, status=status, **BID)
            detail = self.project_detail(project).data["deletion"]
            self.assertIsNone(detail["mode"])
            self.assertIn("unresolved proposals", detail["reason"])
            self.assertEqual(self.delete(project, "soft").status_code, 409)
        project = new_project(self.owner, "IN_PROGRESS")
        self.assertIn("in-progress", self.delete(project, "soft").data["detail"])
        proposal = Proposal.objects.create(project=project, applicant=self.bidder, status="ACCEPTED", **BID)
        contract = Contract.objects.create(project=project, proposal=proposal)
        result = self.delete(project, "soft")
        self.assertEqual(result.status_code, 409)
        self.assertIn("active contract", result.data["detail"])
        self.assertEqual(self.client.get(f"{BASE}contracts/{contract.pk}/").status_code, 200)

    def test_soft_deletion_preserves_completed_contract_and_all_participant_history(self):
        project = new_project(self.owner, "COMPLETED")
        proposal = Proposal.objects.create(project=project, applicant=self.bidder, status="ACCEPTED", **BID)
        contract = Contract.objects.create(
            project=project, proposal=proposal, status="COMPLETED", completed_at=timezone.now(),
        )
        delivery = contract.submissions.create(status="APPROVED", **DELIVERY)
        review = Review.objects.create(
            contract=contract, reviewer=self.owner, recipient=self.bidder, rating=5, feedback="Delivered on time.",
        )
        conversation = Conversation.objects.create(proposal=proposal, owner=self.owner, applicant=self.bidder)
        message = Message.objects.create(conversation=conversation, sender=self.bidder, text="Handover is complete.")
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.project_detail(project).data["deletion"]["mode"], "soft")
        self.assertEqual(self.delete(project, "soft").data, {"mode": "soft"})
        self.assertEqual(self.client.get(f"{BASE}mine/").data["count"], 0)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["status_counts"]["COMPLETED"], 0)
        for participant in (self.owner, self.bidder):
            self.client.force_authenticate(participant)
            self.assertEqual(self.client.get(f"{BASE}contracts/{contract.pk}/").data["project_title"], project.title)
            rows = self.client.get(f"{BASE}contracts/{contract.pk}/submissions/").data["results"]
            self.assertEqual(rows[0]["id"], delivery.pk)
            feedback = self.client.get(f"/api/reviews/contracts/{contract.pk}/").data["results"]
            self.assertEqual(feedback[0]["id"], review.pk)
            messages = self.client.get(f"/api/messages/conversations/{conversation.pk}/messages/").data["results"]
            self.assertEqual(messages[0]["id"], message.pk)
        self.client.force_authenticate(self.recruiter)
        self.assertEqual(self.client.get(f"{BASE}contracts/{contract.pk}/").status_code, 404)

    def test_soft_deleted_open_project_is_hidden_everywhere_but_staff_can_review_evidence(self):
        project = new_project(self.owner)
        SavedProject.objects.create(project=project, user=self.bidder)
        self.client.force_authenticate(self.bidder)
        for path in ("", "saved/", "recommended/"):
            self.assertEqual(self.client.get(f"{BASE}{path}").data["count"], 1)
        report = self.client.post("/api/reports/", {
            "target_type": "project", "target_id": project.pk, "reason": "Check the listing evidence.",
        }, format="json")
        self.assertEqual(report.status_code, 201)
        report_id = report.data["id"]
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["open_projects"], 1)
        self.assertEqual(self.delete(project).status_code, 409)
        self.assertEqual(self.delete(project, "soft").status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["open_projects"], 0)
        self.assertEqual(self.client.get(f"{BASE}mine/", {"status": "OPEN"}).data["count"], 0)
        self.assertIsNotNone(self.project_detail(project).data["deleted_at"])
        self.assertEqual(self.project_detail(project).data["status_options"], [])
        self.assertEqual(self.client.post(f"{BASE}mine/{project.pk}/restore/").status_code, 404)
        self.assertEqual(self.client.post(f"{BASE}mine/{project.pk}/status/", {"status": "OPEN"}).status_code, 404)
        self.assertEqual(self.client.patch(f"{BASE}mine/{project.pk}/", {"title": "Changed"}).status_code, 404)
        self.assertEqual(self.delete(project, "soft").status_code, 404)
        self.client.force_authenticate(self.bidder)
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
        self.assertEqual(self.client.put(f"{BASE}saved/{project.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"{BASE}{project.pk}/proposals/", BID).status_code, 404)
        for path in ("", "saved/", "recommended/"):
            self.assertEqual(self.client.get(f"{BASE}{path}").data["count"], 0)
        self.assertEqual(self.client.get(f"{BASE}mine/counts/").data["saved_projects"], 0)
        self.assertEqual(self.client.get("/api/reports/").data["results"][0]["id"], report_id)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/admin/stats/").data["projects"]["total"], 0)
        self.assertEqual(self.client.get("/api/admin/content/project/").data["results"][0]["status"], "DELETED")
        evidence = self.client.get("/api/admin/reports/").data["results"][0]
        self.assertEqual((evidence["id"], evidence["subject"]), (report_id, project.title))
        resolved = self.client.post(f"/api/admin/reports/{report_id}/resolve/", {
            "action": "hide", "reason": "Decision after review.",
        }, format="json")
        self.assertEqual(resolved.status_code, 200, resolved.data)
        visibility = self.client.patch(f"/api/admin/content/project/{project.pk}/visibility/", {
            "hidden": False, "reason": "Finish checking visibility.",
        }, format="json")
        self.assertEqual(visibility.status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}{project.pk}/").status_code, 404)
        self.assertTrue(Report.objects.filter(pk=report_id, project=project).exists())
        self.assertTrue(AuditLog.objects.filter(target_kind="project", target_id=project.pk).exists())

    def test_staff_holds_block_deletion_and_past_audit_entries_require_retention(self):
        self.client.force_authenticate(self.owner)
        hidden = new_project(self.owner, "DRAFT", is_moderated=True)
        self.assertEqual(self.delete(hidden).status_code, 409)
        for action, changes in (("listing_status", {"status": "CANCELLED"}), ("content_visibility", {"hidden": False})):
            project = new_project(self.owner, "CANCELLED")
            entry = AuditLog.objects.create(
                actor=self.staff, action=action, target_kind="project", target_id=project.pk,
                reason="Review decision.", after=changes,
            )
            self.assertEqual(self.delete(project).status_code, 409)
            expected = 409 if action == "listing_status" else 200
            self.assertEqual(self.delete(project, "soft").status_code, expected)
            self.assertTrue(AuditLog.objects.filter(pk=entry.pk, after=changes).exists())

    def test_database_rejects_direct_permanent_deletion_of_retained_or_audited_projects(self):
        kept = new_project(self.owner, deleted_at=timezone.now())
        audited = new_project(self.owner)
        AuditLog.objects.create(
            actor=self.staff, action="content_visibility", target_kind="project", target_id=audited.pk,
            reason="History must remain.", after={"hidden": False},
        )
        for project in (kept, audited):
            with self.assertRaises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("DELETE FROM freelancing_project WHERE id = %s", [project.pk])
            self.assertTrue(Project.objects.filter(pk=project.pk).exists())


class ConcurrentProjectDeletionTests(TransactionTestCase):
    def test_permanent_delete_races_with_new_bid_or_report(self):
        self.assertEqual(connection.vendor, "postgresql")
        for action in ("bid", "report"):
            with self.subTest(action=action):
                owner = account(f"delete-race-owner-{action}")
                bidder = account(f"delete-race-member-{action}")
                project = new_project(owner)
                barrier = Barrier(2)

                def request(user, method, path, data):
                    close_old_connections()
                    try:
                        client = APIClient()
                        client.force_authenticate(user)
                        barrier.wait(timeout=10)
                        return getattr(client, method)(path, data, format="json").status_code
                    finally:
                        connections.close_all()

                path, data = (f"{BASE}{project.pk}/proposals/", BID) if action == "bid" else ("/api/reports/", {
                    "target_type": "project", "target_id": project.pk, "reason": "Review this project.",
                })
                with ThreadPoolExecutor(max_workers=2) as workers:
                    deletion = workers.submit(request, owner, "delete", delete_url(project), delete_body(project))
                    creation = workers.submit(request, bidder, "post", path, data)
                    outcomes = (deletion.result(timeout=20), creation.result(timeout=20))
                self.assertIn(outcomes, [(200, 404), (409, 201)])
                retained = outcomes == (409, 201)
                self.assertEqual(Project.objects.filter(pk=project.pk).exists(), retained)
                dependent = Proposal if action == "bid" else Report
                self.assertEqual(dependent.objects.filter(project_id=project.pk).exists(), retained)
