from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Conversation(models.Model):
    application = models.OneToOneField(
        "applications.Application", on_delete=models.PROTECT, null=True, related_name="conversation",
    )
    proposal = models.OneToOneField(
        "freelancing.Proposal", on_delete=models.PROTECT, null=True, related_name="conversation",
    )
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    last_message = models.ForeignKey("Message", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]
        indexes = [
            models.Index(fields=["owner", "-updated_at", "-id"], name="conversation_owner_inbox"),
            models.Index(fields=["applicant", "-updated_at", "-id"], name="conversation_applicant_inbox"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(application__isnull=False, proposal__isnull=True)
                | Q(application__isnull=True, proposal__isnull=False),
                name="conversation_one_context",
            ),
            models.CheckConstraint(condition=~Q(owner=F("applicant")), name="conversation_distinct_users"),
        ]


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    text = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["conversation", "-id"], name="message_thread_history"),
            models.Index(fields=["sender", "created_at"], name="message_sender_rate"),
        ]


class ReadState(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="read_states")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    last_read_message = models.ForeignKey(Message, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["conversation", "user"], name="one_conversation_read_state"),
        ]
