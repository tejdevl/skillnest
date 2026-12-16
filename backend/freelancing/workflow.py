from django.utils import timezone

from jobs.workflow import WorkflowConflict
from notifications.events import notification, notify
from notifications.models import Notification

from .models import Contract, Project, Proposal, WorkSubmission
from .serializers import ProjectWriteSerializer


def reject_pending_proposals(project, except_pk=None):
    pending = project.proposals.filter(status__in=[Proposal.Status.SUBMITTED, Proposal.Status.SHORTLISTED]).exclude(
        pk=except_pk
    )
    events = [
        notification(Notification.Kind.PROPOSAL_STATUS, applicant_id, "proposal", pk, Proposal.Status.REJECTED)
        for pk, applicant_id in pending.values_list("pk", "applicant_id")
    ]
    pending.update(status=Proposal.Status.REJECTED, updated_at=timezone.now())
    Notification.objects.bulk_create(events, ignore_conflicts=True)


# All workflow writes take the project lock first, including submission review.
def change_project_status(project, status, proposal_deadline=None):
    if status == Project.Status.OPEN:
        if reason := project.opening_block():
            raise WorkflowConflict(reason)
        deadline = proposal_deadline if proposal_deadline is not None else project.proposal_deadline
        if proposal_deadline is None and deadline < timezone.localdate():
            raise WorkflowConflict("Set a proposal deadline of today or later to open this project.")
        # Reuse draft field validation without rewriting any of the listing's terms.
        data = {
            name: getattr(project, name)
            for name in ProjectWriteSerializer.Meta.fields if name != "required_skills"
        }
        data["proposal_deadline"] = deadline
        data["required_skills"] = list(project.required_skills.values_list("name", flat=True))
        ProjectWriteSerializer(data=data).is_valid(raise_exception=True)
    elif status not in project.status_options():
        raise WorkflowConflict("This project cannot move to the requested status.")
    if status == Project.Status.CANCELLED:
        reject_pending_proposals(project)
    project.set_status(status, proposal_deadline=proposal_deadline)


def restore_project(project):
    if project.deleted_at is not None:
        raise WorkflowConflict("A deleted project cannot be restored.")
    if project.status != Project.Status.ARCHIVED:
        raise WorkflowConflict("Only archived projects can be restored.")

    contract = Contract.objects.select_related("proposal").filter(project=project).first()
    proposals = project.proposals.all()
    if contract:
        if contract.status != Contract.Status.COMPLETED:
            raise WorkflowConflict("This project cannot be restored while it has an unfinished contract.")
        if (
            contract.proposal.project_id != project.pk
            or contract.proposal.status != Proposal.Status.ACCEPTED
            or proposals.exclude(pk=contract.proposal_id).exclude(status=Proposal.Status.REJECTED).exists()
        ):
            raise WorkflowConflict("The contract and proposal history disagree. Contact support to review this project.")
        safe_status = Project.Status.COMPLETED
    else:
        if proposals.exclude(status=Proposal.Status.REJECTED).exists():
            raise WorkflowConflict("The proposal history has unresolved bids or an award without a contract. Contact support to review this project.")
        safe_status = Project.Status.CANCELLED if proposals.exists() else Project.Status.DRAFT

    previous = project.archived_from_status
    # A recorded cancellation is valid even if the open project never received a bid.
    if previous == Project.Status.CANCELLED and safe_status == Project.Status.DRAFT:
        safe_status = previous
    if previous is not None and previous != safe_status:
        raise WorkflowConflict("The recorded archive status disagrees with the project history. Contact support to review this project.")
    project.set_status(safe_status)


def review_proposal(proposal, status):
    if status not in proposal.review_options():
        raise WorkflowConflict("This proposal cannot move to the requested status.")
    proposal.status = status
    proposal.save(update_fields=["status", "updated_at"])
    if status == Proposal.Status.ACCEPTED:
        contract = Contract.objects.create(project=proposal.project, proposal=proposal)
        notify(Notification.Kind.CONTRACT_AWARDED, proposal.applicant_id, "contract", contract.pk)
        reject_pending_proposals(proposal.project, except_pk=proposal.pk)
        proposal.project.set_status(Project.Status.IN_PROGRESS)
    else:
        notify(Notification.Kind.PROPOSAL_STATUS, proposal.applicant_id, "proposal", proposal.pk, status)


def review_submission(submission, status, revision_notes=""):
    contract = submission.contract
    if contract.status != Contract.Status.ACTIVE or submission.status != WorkSubmission.Status.SUBMITTED:
        raise WorkflowConflict("This submission is no longer awaiting review.")
    now = timezone.now()
    submission.status = status
    submission.revision_notes = revision_notes
    submission.reviewed_at = now
    submission.save(update_fields=["status", "revision_notes", "reviewed_at"])
    if status == WorkSubmission.Status.APPROVED:
        contract.status = Contract.Status.COMPLETED
        contract.completed_at = now
        contract.save(update_fields=["status", "completed_at"])
        contract.project.set_status(Project.Status.COMPLETED)
        notify(Notification.Kind.CONTRACT_COMPLETED, contract.proposal.applicant_id, "contract", contract.pk)
    else:
        notify(Notification.Kind.REVISION_REQUESTED, contract.proposal.applicant_id, "submission", submission.pk)
