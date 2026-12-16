from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections, connections
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from applications.models import Application
from companies.models import Company
from freelancing.models import Project, Proposal
from jobs.models import Job
from notifications.models import Notification

from .models import Conversation, Message


INBOX = "/api/messages/conversations/"


class ContextFixtures:
    @classmethod
    def make_contexts(cls):
        cls.owner = User.objects.create_user(email="owner@example.test", role=User.Role.RECRUITER, first_name="Owner")
        cls.member = User.objects.create_user(email="member@example.test", first_name="Applicant")
        cls.other = User.objects.create_user(email="other@example.test", is_staff=True)
        cls.company = Company.objects.create(owner=cls.owner, name="Blue Peak", industry="Technology", location="Pune")
        cls.job = Job.objects.create(
            company=cls.company, title="Engineer", description="Build a product", requirements="Python", location="Pune",
            work_mode="REMOTE", employment_type="FULL_TIME", deadline=timezone.localdate(), status=Job.Status.PUBLISHED,
        )
        cls.project = cls.make_project()

    @classmethod
    def make_project(cls):
        return Project.objects.create(
            owner=cls.owner, title="Reporting dashboard", description="Build accessible reports",
            category="Development", budget_min=500, budget_max=900, currency="USD", delivery_days=15,
            proposal_deadline=timezone.localdate(), status=Project.Status.OPEN, opened_at=timezone.now(),
        )

    def make_application(self):
        return Application.objects.create(job=self.job, applicant=self.member, resume="test-resume.pdf")

    def make_proposal(self, project=None):
        return Proposal.objects.create(
            project=project or self.project, applicant=self.member, description="I can build this",
            duration_days=12, bid_amount=650,
        )

    def start(self, kind, context_id, client=None):
        return (client or self.client).post(INBOX, {"context_type": kind, "context_id": context_id}, format="json")


class MessagingTests(ContextFixtures, APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_contexts()

    def start_application(self):
        self.client.force_authenticate(self.owner)
        response = self.start("application", self.make_application().pk)
        self.assertEqual(response.status_code, 201, response.data)
        return f"{INBOX}{response.data['id']}/"

    def test_participants_only_and_duplicate_contexts(self):
        application = self.make_application()
        self.assertEqual(self.start("application", application.pk).status_code, 401)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.start("application", application.pk).status_code, 404)
        self.assertEqual(self.start("proposal", self.make_proposal().pk).status_code, 404)
        self.client.force_authenticate(self.member)
        response = self.start("application", application.pk)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["participant_name"], "Owner")
        self.assertNotIn(self.owner.email, str(response.data))
        url = f"{INBOX}{response.data['id']}/"
        self.client.force_authenticate(self.owner)
        reopened = self.start("application", application.pk)
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.data["id"], response.data["id"])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(INBOX).data["count"], 0)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(f"{url}messages/").status_code, 404)
        self.assertEqual(self.client.post(f"{url}messages/", {"text": "unauthorized"}).status_code, 404)
        self.assertEqual(self.client.post(f"{url}read/", {"message_id": 1}).status_code, 404)
        self.assertEqual(Conversation.objects.count(), 1)

    def test_plain_text_latest_message_and_read_cursor_isolation(self):
        url = self.start_application()
        for text in ("   ", "x" * 2001, 123, "x\u0000y"):
            self.assertEqual(self.client.post(f"{url}messages/", {"text": text}, format="json").status_code, 400)
        sent = self.client.post(
            f"{url}messages/", {"text": "  <b>Text</b>\nHello  ", "sender": self.other.pk}, format="json",
        )
        self.assertEqual(sent.status_code, 201, sent.data)
        self.assertEqual(sent.data["sender_id"], self.owner.pk)
        self.assertEqual(sent.data["text"], "<b>Text</b>\nHello")
        first = sent.data["id"]
        second = self.client.post(f"{url}messages/", {"text": "Next"}).data["id"]
        self.assertEqual(self.client.get("/api/messages/unread-count/").data["unread_count"], 0)
        self.assertFalse(Notification.objects.filter(recipient=self.owner).exists())
        self.assertEqual(Notification.objects.filter(recipient=self.member).count(), 2)
        self.client.force_authenticate(self.member)
        inbox = self.client.get(INBOX)
        self.assertIn("no-store", inbox["Cache-Control"])
        self.assertEqual(inbox.data["results"][0]["last_message"]["id"], second)
        self.assertEqual(inbox.data["results"][0]["unread_count"], 2)
        self.assertEqual(self.client.get("/api/messages/unread-count/").data["unread_count"], 2)
        self.assertEqual(self.client.post(f"{url}read/", {"message_id": first}).status_code, 204)
        reply = self.client.post(f"{url}messages/", {"text": "Reply"})
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(self.client.get(url).data["unread_count"], 1)
        for marker in (second, first, second):
            self.assertEqual(self.client.post(f"{url}read/", {"message_id": marker}).status_code, 204)
        self.assertEqual(self.client.get(url).data["unread_count"], 0)
        self.assertEqual(Notification.objects.filter(recipient=self.member, read_at__isnull=True).count(), 2)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(url).data["unread_count"], 1)

    def test_history_cursor_and_cross_thread_read(self):
        url = self.start_application()
        conversation = Conversation.objects.get()
        Message.objects.bulk_create([Message(conversation=conversation, sender=self.member, text=str(i)) for i in range(32)])
        first = self.client.get(f"{url}messages/").data
        self.assertEqual(len(first["results"]), 30)
        self.assertEqual(first["results"][0]["text"], "31")
        self.assertEqual(self.client.post(f"{url}messages/", {"text": "More"}).status_code, 201)
        older = self.client.get(first["next"]).data
        self.assertEqual([item["text"] for item in older["results"]], ["1", "0"])
        proposal = self.make_proposal()
        second = self.start("proposal", proposal.pk).data
        self.assertEqual(
            self.client.post(f"{INBOX}{second['id']}/read/", {"message_id": first["results"][0]["id"]}).status_code, 404,
        )

    def test_ineligible_records_keep_existing_history_read_only(self):
        url = self.start_application()
        sent = self.client.post(f"{url}messages/", {"text": "Hello"})
        self.company.is_active = False
        self.company.save(update_fields=["is_active"])
        self.assertFalse(self.client.get(url).data["can_send"])
        self.assertEqual(self.client.get(f"{url}messages/").data["results"][0]["id"], sent.data["id"])
        self.assertEqual(self.client.post(f"{url}messages/", {"text": "Again"}).status_code, 409)
        proposal = self.make_proposal()
        created = self.start("proposal", proposal.pk)
        proposal_url = f"{INBOX}{created.data['id']}/"
        cancelled = self.client.post(reverse("my-project-status", args=[self.project.pk]), {"status": "CANCELLED"})
        self.assertEqual(cancelled.status_code, 200)
        self.assertFalse(self.client.get(proposal_url).data["can_send"])
        self.assertEqual(self.start("proposal", proposal.pk).status_code, 409)
        self.assertEqual(self.client.post(f"{proposal_url}messages/", {"text": "Again"}).status_code, 409)

    def test_accepted_proposal_and_contract_share_the_same_thread(self):
        proposal = self.make_proposal()
        self.client.force_authenticate(self.owner)
        thread = self.start("proposal", proposal.pk).data
        response = self.client.post(reverse("proposal-status", args=[self.project.pk, proposal.pk]), {"status": "ACCEPTED"})
        self.assertEqual(response.status_code, 200, response.data)
        self.client.force_authenticate(self.member)
        contract_id = response.data["contract_id"]
        contract_thread = self.start("contract", contract_id)
        self.assertEqual(contract_thread.status_code, 200)
        self.assertEqual(contract_thread.data["id"], thread["id"])
        self.assertEqual(contract_thread.data["context"]["contract_id"], contract_id)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.start("contract", contract_id).status_code, 404)

    def test_inbox_pages_are_recipient_scoped_and_count_unread(self):
        for index in range(21):
            proposal = self.make_proposal(self.make_project())
            thread = Conversation.objects.create(proposal=proposal, owner=self.owner, applicant=self.member)
            Message.objects.create(conversation=thread, sender=self.member, text=str(index))
        self.client.force_authenticate(self.owner)
        first = self.client.get(INBOX)
        last = self.client.get(first.data["next"])
        self.assertEqual(first.data["count"], 21)
        self.assertEqual(len(first.data["results"]), 20)
        self.assertEqual(len(last.data["results"]), 1)
        self.assertTrue(all(item["unread_count"] == 1 for item in first.data["results"] + last.data["results"]))


class MessagingConcurrencyTests(ContextFixtures, TransactionTestCase):
    def setUp(self):
        self.make_contexts()

    def concurrent(self, operation, arguments):
        barrier = Barrier(len(arguments))

        def call(argument):
            close_old_connections()
            try:
                client = APIClient()
                barrier.wait(timeout=10)
                return operation(client, argument)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(arguments)) as pool:
            return list(pool.map(call, arguments))

    def test_parallel_opens_create_one_thread(self):
        application = self.make_application()

        def open_thread(client, user):
            client.force_authenticate(user)
            return self.start("application", application.pk, client)

        responses = self.concurrent(open_thread, [self.owner, self.member])
        self.assertEqual(sorted(response.status_code for response in responses), [200, 201])
        self.assertEqual({response.data["id"] for response in responses}, {Conversation.objects.get().pk})

    def test_rate_limit_serializes_sends_across_threads(self):
        threads = [
            Conversation.objects.create(proposal=self.make_proposal(project), owner=self.owner, applicant=self.member)
            for project in [self.project, self.make_project()]
        ]
        Message.objects.bulk_create([Message(conversation=threads[0], sender=self.member, text="Early") for _ in range(19)])

        def send(client, thread):
            client.force_authenticate(self.member)
            return client.post(f"{INBOX}{thread.pk}/messages/", {"text": "Concurrent"})

        responses = self.concurrent(send, threads)
        self.assertEqual(sorted(response.status_code for response in responses), [201, 429])
        self.assertGreater(int(next(response["Retry-After"] for response in responses if response.status_code == 429)), 0)
        self.assertEqual(Message.objects.count(), 20)
        self.assertEqual(Notification.objects.count(), 1)
