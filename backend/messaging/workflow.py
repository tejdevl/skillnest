from datetime import timedelta

from django.db.models import BigIntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import Throttled

from accounts.models import User
from applications.models import Application
from freelancing.models import Contract, Project, Proposal
from jobs.models import Job
from jobs.workflow import WorkflowConflict, lock_job
from notifications.events import notify
from notifications.models import Notification

from .models import Conversation, Message, ReadState


def conversations_for(user):
    return Conversation.objects.filter(Q(owner=user) | Q(applicant=user))


def unread_messages(user):
    cursor = ReadState.objects.filter(conversation_id=OuterRef("conversation_id"), user=user)
    return Message.objects.filter(
        Q(conversation__owner=user) | Q(conversation__applicant=user),
        pk__gt=Coalesce(Subquery(cursor.values("last_read_message_id")), Value(0), output_field=BigIntegerField()),
    ).exclude(sender=user)


def lock_context(user, context_type, pk):
    # Use the same first locks as the application and proposal workflows.
    if context_type == "application":
        applications = Application.objects.filter(Q(applicant=user) | Q(job__company__owner=user))
        application = get_object_or_404(applications, pk=pk)
        job = lock_job(Job.objects.all(), application.job_id)
        application = get_object_or_404(applications.select_for_update(of=("self",)), pk=pk, job=job)
        application.job = job
        return "application", application, job.company.owner_id

    proposals = Proposal.objects.filter(Q(applicant=user) | Q(project__owner=user))
    if context_type == "contract":
        contract = get_object_or_404(Contract.objects.filter(proposal__in=proposals), pk=pk)
        pk = contract.proposal_id
    project_ids = proposals.filter(pk=pk).values("project_id")
    project = get_object_or_404(Project.objects.select_for_update(), pk__in=project_ids)
    proposal = get_object_or_404(proposals.select_related("contract"), pk=pk, project=project)
    proposal.project = project
    return "proposal", proposal, project.owner_id


def open_conversation(user, context_type, pk):
    relation, context, owner_id = lock_context(user, context_type, pk)
    if owner_id == context.applicant_id or not context.can_message:
        raise WorkflowConflict("Messaging is unavailable for this record.")
    return Conversation.objects.get_or_create(
        **{relation: context}, defaults={"owner_id": owner_id, "applicant_id": context.applicant_id},
    )


def send_message(conversation, user, text):
    context_type = "application" if conversation.application_id else "proposal"
    context_id = conversation.application_id or conversation.proposal_id
    _, context, _ = lock_context(user, context_type, context_id)
    if not context.can_message:
        raise WorkflowConflict("This conversation is read-only.")
    conversation = conversations_for(user).select_for_update().get(pk=conversation.pk)

    # Serialize sends by this account across all conversations. NO KEY UPDATE
    # permits the foreign-key checks for messages and notifications to proceed.
    User.objects.select_for_update(no_key=True).get(pk=user.pk)
    now = timezone.now()
    recent = Message.objects.filter(sender=user, created_at__gt=now - timedelta(minutes=1))
    oldest = list(recent.order_by("-created_at").values_list("created_at", flat=True)[19:20])
    if oldest:
        raise Throttled(wait=(oldest[0] + timedelta(minutes=1) - now).total_seconds())

    message = Message.objects.create(conversation=conversation, sender=user, text=text)
    conversation.last_message = message
    conversation.save(update_fields=["last_message", "updated_at"])
    recipient_id = conversation.applicant_id if user.pk == conversation.owner_id else conversation.owner_id
    notify(Notification.Kind.MESSAGE_RECEIVED, recipient_id, "message", message.pk)
    return message
