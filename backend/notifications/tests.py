from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from applications.models import Application
from applications.resumes import PrivateResumeStorage
from applications.tests import pdf
from freelancing.models import Contract, Proposal
from messaging.models import Conversation, Message
from messaging.tests import INBOX, ContextFixtures

from .events import notify
from .models import Notification


ALERTS = "/api/notifications/"


class NotificationTests(ContextFixtures, APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_contexts()

    def setUp(self):
        self.resume_dir = self.enterContext(TemporaryDirectory())
        storage = PrivateResumeStorage(location=self.resume_dir)
        self.enterContext(patch.object(Application._meta.get_field("resume"), "storage", storage))

    def apply(self):
        self.client.force_authenticate(self.member)
        return self.client.post(reverse("application-create"), {
            "job": self.job.pk, "resume": SimpleUploadedFile("resume.pdf", pdf(), "application/pdf"),
        })

    def propose(self, user):
        self.client.force_authenticate(user)
        return self.client.post(reverse("submit-proposal", args=[self.project.pk]), {
            "description": "I can build this", "duration_days": 12, "bid_amount": "650.00",
        })

    def review_proposal(self, proposal_id, status):
        self.client.force_authenticate(self.owner)
        return self.client.post(reverse("proposal-status", args=[self.project.pk, proposal_id]), {"status": status})

    def assert_event(self, recipient, kind, status="", **record):
        self.assertEqual(Notification.objects.filter(recipient=recipient, kind=kind, status=status, **record).count(), 1)

    def test_application_receipt_review_and_withdrawal(self):
        response = self.apply()
        self.assertEqual(response.status_code, 201, response.data)
        application_id = response.data["id"]
        self.assert_event(self.owner, Notification.Kind.APPLICATION_RECEIVED, application_id=application_id)
        self.assertEqual(self.apply().status_code, 409)
        self.client.force_authenticate(self.owner)
        review = reverse("application-review", args=[self.job.pk, application_id])
        self.assertEqual(self.client.post(review, {"status": "SHORTLISTED"}).status_code, 200)
        self.assertEqual(self.client.post(review, {"status": "SHORTLISTED"}).status_code, 409)
        self.assert_event(self.member, Notification.Kind.APPLICATION_STATUS, "SHORTLISTED", application_id=application_id)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.post(reverse("application-withdraw", args=[application_id])).status_code, 200)
        self.assert_event(self.owner, Notification.Kind.APPLICATION_STATUS, "WITHDRAWN", application_id=application_id)
        self.assertEqual(Notification.objects.count(), 3)

    def test_proposal_award_automatic_rejection_deliveries_and_completion(self):
        bid = self.propose(self.member)
        second = self.propose(self.other)
        self.assertEqual([bid.status_code, second.status_code], [201, 201])
        self.assert_event(self.owner, Notification.Kind.PROPOSAL_RECEIVED, proposal_id=bid.data["id"])
        self.assert_event(self.owner, Notification.Kind.PROPOSAL_RECEIVED, proposal_id=second.data["id"])
        self.assertEqual(self.review_proposal(bid.data["id"], "SHORTLISTED").status_code, 200)
        self.assert_event(self.member, Notification.Kind.PROPOSAL_STATUS, "SHORTLISTED", proposal_id=bid.data["id"])
        award = self.review_proposal(bid.data["id"], "ACCEPTED")
        self.assertEqual(award.status_code, 200, award.data)
        contract_id = award.data["contract_id"]
        self.assert_event(self.member, Notification.Kind.CONTRACT_AWARDED, contract_id=contract_id)
        self.assert_event(self.other, Notification.Kind.PROPOSAL_STATUS, "REJECTED", proposal_id=second.data["id"])
        for approval in ("REVISION_REQUESTED", "APPROVED"):
            self.client.force_authenticate(self.member)
            delivery = self.client.post(reverse("contract-submissions", args=[contract_id]), {
                "notes": "Delivery ready", "delivery_links": ["https://example.test/delivery"],
            }, format="json")
            self.assertEqual(delivery.status_code, 201, delivery.data)
            submission_id = delivery.data["id"]
            self.assert_event(self.owner, Notification.Kind.WORK_DELIVERED, submission_id=submission_id)
            self.client.force_authenticate(self.owner)
            review_url = reverse("submission-review", args=[contract_id, submission_id])
            review_data = {"status": approval}
            if approval == "REVISION_REQUESTED":
                review_data["revision_notes"] = "Please revise"
            review = self.client.post(review_url, review_data)
            self.assertEqual(review.status_code, 200, review.data)
            self.assertEqual(self.client.post(review_url, review_data).status_code, 409)
            if approval == "REVISION_REQUESTED":
                self.assert_event(self.member, Notification.Kind.REVISION_REQUESTED, submission_id=submission_id)
            else:
                self.assert_event(self.member, Notification.Kind.CONTRACT_COMPLETED, contract_id=contract_id)
        self.assertEqual(Notification.objects.count(), 9)

    def test_alert_recipient_isolation_and_idempotent_reads(self):
        self.assertEqual(self.client.get(ALERTS).status_code, 401)
        self.assertEqual(self.client.get(f"{ALERTS}unread-count/").status_code, 401)
        self.assertEqual(self.client.post(f"{ALERTS}read-all/").status_code, 401)
        application = self.apply().data
        proposal = self.propose(self.member).data
        self.review_proposal(proposal["id"], "SHORTLISTED")
        self.client.force_authenticate(self.owner)
        owner_feed = self.client.get(ALERTS)
        self.assertIn("no-store", owner_feed["Cache-Control"])
        self.assertEqual(owner_feed.data["count"], 2)
        newest, oldest = owner_feed.data["results"]
        self.assertEqual(newest["subject"]["id"], proposal["id"])
        self.assertEqual(oldest["subject"]["id"], application["id"])
        self.assertTrue(oldest["subject"]["is_owner"])
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get(ALERTS).data["count"], 1)
        self.assertEqual(self.client.post(f"{ALERTS}{newest['id']}/read/").status_code, 404)
        self.assertEqual(self.client.post(f"{ALERTS}read-all/").status_code, 204)
        self.assertEqual(self.client.get(f"{ALERTS}unread-count/").data["unread_count"], 0)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f"{ALERTS}unread-count/").data["unread_count"], 2)
        for _ in range(2):
            self.assertEqual(self.client.post(f"{ALERTS}{newest['id']}/read/").status_code, 204)
        self.assertEqual(self.client.get(f"{ALERTS}unread-count/").data["unread_count"], 1)
        self.assertEqual(self.client.post(f"{ALERTS}read-all/").status_code, 204)
        self.assertEqual(self.client.get(f"{ALERTS}unread-count/").data["unread_count"], 0)

    def test_notification_replay_is_unique_and_list_is_paginated(self):
        proposal = self.make_proposal()
        for _ in range(2):
            notify(Notification.Kind.PROPOSAL_RECEIVED, self.owner.pk, "proposal", proposal.pk)
        self.assertEqual(Notification.objects.count(), 1)
        for _ in range(21):
            proposal = self.make_proposal(self.make_project())
            notify(Notification.Kind.PROPOSAL_RECEIVED, self.owner.pk, "proposal", proposal.pk)
        self.client.force_authenticate(self.owner)
        page = self.client.get(ALERTS)
        self.assertEqual(len(page.data["results"]), 20)
        self.assertEqual(len(self.client.get(page.data["next"]).data["results"]), 2)

    def test_failures_roll_back_business_records_events_and_resume(self):
        def failing_event(*args):
            notify(*args)
            raise RuntimeError("Simulated notification transaction failure")

        with patch("applications.views.notify", side_effect=failing_event):
            with self.assertRaises(RuntimeError):
                self.apply()
        self.assertFalse(Application.objects.exists())
        self.assertFalse(list(Path(self.resume_dir).rglob("*.pdf")))
        self.assertFalse(Notification.objects.exists())

        proposal = self.make_proposal()
        with patch("freelancing.workflow.notify", side_effect=failing_event):
            with self.assertRaises(RuntimeError):
                self.review_proposal(proposal.pk, "ACCEPTED")
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, Proposal.Status.SUBMITTED)
        self.assertFalse(Contract.objects.exists())
        self.assertFalse(Notification.objects.exists())

        thread = self.start("proposal", proposal.pk).data
        with patch("messaging.workflow.notify", side_effect=failing_event):
            with self.assertRaises(RuntimeError):
                self.client.post(f"{INBOX}{thread['id']}/messages/", {"text": "Roll back"})
        self.assertFalse(Message.objects.exists())
        self.assertIsNone(Conversation.objects.get().last_message_id)
        self.assertFalse(Notification.objects.exists())
