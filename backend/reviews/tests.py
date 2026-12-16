from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import IntegrityError, connections, transaction
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from freelancing.models import Contract, Proposal
from messaging.tests import ContextFixtures

from .models import Review


class ReviewFixtures(ContextFixtures):
    def make_contract(self, status=Contract.Status.COMPLETED):
        proposal = self.make_proposal()
        proposal.status = Proposal.Status.ACCEPTED
        proposal.save(update_fields=["status"])
        contract = Contract.objects.create(
            project=self.project, proposal=proposal, status=status,
            completed_at=timezone.now() if status == Contract.Status.COMPLETED else None,
        )
        return contract, reverse("contract-reviews", args=[contract.pk])


class ReviewTests(ReviewFixtures, APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_contexts()

    def test_only_completed_contract_participants_can_read_or_review(self):
        _, path = self.make_contract(Contract.Status.ACTIVE)
        self.assertEqual(self.client.get(path).status_code, 401)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.post(path, {"rating": 3, "feedback": "Feedback"}, format="json").status_code, 404)
        self.client.force_authenticate(self.member)
        self.assertFalse(self.client.get(path).data["can_review"])
        self.assertEqual(self.client.post(path, {"rating": 3, "feedback": "Feedback"}, format="json").status_code, 409)

    def test_both_participants_review_once_and_identity_is_server_assigned(self):
        contract, path = self.make_contract()
        for user, other, rating in [(self.owner, self.member, 5), (self.member, self.owner, 4)]:
            self.client.force_authenticate(user)
            self.assertTrue(self.client.get(path).data["can_review"])
            data = {"rating": rating, "feedback": "  <b>Good work</b>  ", "reviewer": other.pk,
                    "recipient": user.pk, "contract": 999, "is_moderated": True}
            response = self.client.post(path, data, format="json")
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(response.data["reviewer"]["id"], user.pk)
            self.assertEqual(response.data["recipient"]["id"], other.pk)
            self.assertEqual(response.data["feedback"], "<b>Good work</b>")
            self.assertFalse(response.data["is_moderated"])
            self.assertEqual(self.client.post(path, data, format="json").status_code, 409)
            self.assertFalse(self.client.get(path).data["can_review"])
        self.assertEqual(contract.reviews.count(), 2)

    def test_strict_rating_and_feedback_and_database_constraints(self):
        contract, path = self.make_contract()
        self.client.force_authenticate(self.member)
        for overrides in [{"rating": 0}, {"rating": 6}, {"rating": True}, {"rating": 3.0}, {"rating": "4"},
                          {"feedback": " "}, {"feedback": 4}, {"feedback": "x" * 2001}]:
            response = self.client.post(path, {"rating": 4, "feedback": "Good work", **overrides}, format="json")
            self.assertEqual(response.status_code, 400, response.data)
        for recipient, rating in [(self.member, 2), (self.owner, 6)]:
            with self.assertRaises(IntegrityError), transaction.atomic():
                Review.objects.create(contract=contract, reviewer=self.member, recipient=recipient, rating=rating, feedback="Test")
        self.assertFalse(Review.objects.exists())

    def test_legacy_self_contract_cannot_create_review(self):
        self.project.owner = self.member
        self.project.save(update_fields=["owner"])
        _, path = self.make_contract()
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.post(path, {"rating": 4, "feedback": "Test"}, format="json").status_code, 409)

    def test_public_reviews_paginate_and_exclude_hidden_and_inactive(self):
        for rating in [1] * 20 + [5, 2]:
            project = self.make_project()
            contract = Contract.objects.create(
                project=project, proposal=self.make_proposal(project), status=Contract.Status.COMPLETED,
            )
            Review.objects.create(
                contract=contract, reviewer=self.owner, recipient=self.member, rating=rating,
                feedback="Feedback", is_moderated=rating == 2,
            )
        path = reverse("public-user-reviews", args=[self.member.pk])
        first = self.client.get(path).data
        self.assertEqual(first["count"], 21)
        self.assertEqual(first["average_rating"], 1.19)
        self.assertEqual(len(first["results"]), 20)
        self.assertEqual(len(self.client.get(first["next"]).data["results"]), 1)
        self.assertEqual(set(first["recipient"]), {"id", "name"})
        self.assertEqual(set(first["results"][0]), {"id", "reviewer", "rating", "feedback", "created_at"})
        self.assertNotIn(self.owner.email, str(first))
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(path).status_code, 404)
        self.client.force_authenticate(self.member)
        result = self.client.get(path).data
        self.assertEqual(result["count"], 0)
        self.assertIsNone(result["average_rating"])
        self.member.is_active = False
        self.member.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(path).status_code, 404)


class ConcurrentReviewTests(ReviewFixtures, TransactionTestCase):
    def setUp(self):
        self.make_contexts()

    def test_same_reviewer_cannot_submit_concurrently_twice(self):
        contract, path = self.make_contract()
        ready = Barrier(2)

        def create(_):
            try:
                client = APIClient()
                client.force_authenticate(self.owner)
                ready.wait(timeout=10)
                return client.post(path, {"rating": 5, "feedback": "Good work"}, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(create, range(2)))
        self.assertEqual(statuses, [201, 409])
        self.assertEqual(contract.reviews.count(), 1)
