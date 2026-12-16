from django.conf import settings
from django.db import models
from django.db.models import Q


class Notification(models.Model):
    class Kind(models.TextChoices):
        APPLICATION_RECEIVED = "APPLICATION_RECEIVED", "New application"
        APPLICATION_STATUS = "APPLICATION_STATUS", "Application status updated"
        PROPOSAL_RECEIVED = "PROPOSAL_RECEIVED", "New proposal"
        PROPOSAL_STATUS = "PROPOSAL_STATUS", "Proposal status updated"
        CONTRACT_AWARDED = "CONTRACT_AWARDED", "Contract awarded"
        WORK_DELIVERED = "WORK_DELIVERED", "Work delivered"
        REVISION_REQUESTED = "REVISION_REQUESTED", "Revision requested"
        CONTRACT_COMPLETED = "CONTRACT_COMPLETED", "Contract completed"
        MESSAGE_RECEIVED = "MESSAGE_RECEIVED", "New message"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="notifications")
    kind = models.CharField(max_length=24, choices=Kind.choices)
    event_key = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=18, blank=True)
    application = models.ForeignKey("applications.Application", on_delete=models.PROTECT, null=True, related_name="+")
    proposal = models.ForeignKey("freelancing.Proposal", on_delete=models.PROTECT, null=True, related_name="+")
    contract = models.ForeignKey("freelancing.Contract", on_delete=models.PROTECT, null=True, related_name="+")
    submission = models.ForeignKey("freelancing.WorkSubmission", on_delete=models.PROTECT, null=True, related_name="+")
    message = models.ForeignKey("messaging.Message", on_delete=models.PROTECT, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["recipient", "-created_at", "-id"], name="notification_recipient_list"),
            models.Index(fields=["recipient"], condition=Q(read_at__isnull=True), name="notification_unread"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(kind__in=["APPLICATION_RECEIVED", "APPLICATION_STATUS"], application__isnull=False,
                      proposal__isnull=True, contract__isnull=True, submission__isnull=True, message__isnull=True)
                    | Q(kind__in=["PROPOSAL_RECEIVED", "PROPOSAL_STATUS"], proposal__isnull=False,
                        application__isnull=True, contract__isnull=True, submission__isnull=True, message__isnull=True)
                    | Q(kind__in=["CONTRACT_AWARDED", "CONTRACT_COMPLETED"], contract__isnull=False,
                        application__isnull=True, proposal__isnull=True, submission__isnull=True, message__isnull=True)
                    | Q(kind__in=["WORK_DELIVERED", "REVISION_REQUESTED"], submission__isnull=False,
                        application__isnull=True, proposal__isnull=True, contract__isnull=True, message__isnull=True)
                    | Q(kind="MESSAGE_RECEIVED", message__isnull=False,
                        application__isnull=True, proposal__isnull=True, contract__isnull=True, submission__isnull=True)
                ),
                name="notification_context_for_kind",
            ),
        ]
