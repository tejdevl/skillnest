from django.db import IntegrityError
from django.db.models import Exists, F, OuterRef, ProtectedError, Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from jobs.workflow import WorkflowConflict
from moderation.models import AuditLog, Report, ReportTarget

from .models import Contract, Project, Proposal


def with_deletion_history(projects):
    proposals = Proposal.objects.filter(project_id=OuterRef("pk"))
    settled = Q(status=Proposal.Status.REJECTED) | Q(
        status=Proposal.Status.ACCEPTED, contract__status=Contract.Status.COMPLETED,
        contract__project_id=F("project_id"),
    )
    return projects.annotate(
        has_proposals=Exists(proposals),
        has_unresolved_bids=Exists(proposals.exclude(settled)),
        has_moderation_history=(
            Exists(Report.objects.filter(project_id=OuterRef("pk")))
            | Exists(AuditLog.objects.filter(target_kind=ReportTarget.PROJECT, target_id=OuterRef("pk")))
        ),
    )


def deletion_block(project):
    if project.deleted_at is not None:
        return "This project has already been deleted."
    if project.is_moderated or project.staff_cancelled:
        return "A project hidden or cancelled by staff cannot be deleted."
    contract = getattr(project, "contract", None)
    if contract and contract.status != Contract.Status.COMPLETED:
        return "Complete the active contract before deleting this project."
    if Project.Status.IN_PROGRESS in {project.status, project.archived_from_status}:
        return "An in-progress project cannot be deleted."
    if project.status == Project.Status.OPEN and project.has_proposals:
        return "Cancel this project before deleting it. It has received proposals."
    if project.has_unresolved_bids:
        return "This project has unresolved proposals. Resolve them before deleting it."
    if not project.title:
        return "A project needs a title before deletion can be confirmed."
    return None


def deletion_policy(project):
    if reason := deletion_block(project):
        return {"mode": None, "reason": reason}
    retain = (
        project.has_proposals or project.has_moderation_history or hasattr(project, "contract")
        or Project.Status.COMPLETED in {project.status, project.archived_from_status}
    )
    return {"mode": "soft" if retain else "permanent", "reason": None}


def delete_project(project, *, title, mode):
    # The caller holds the project lock. Read related rows after acquiring it
    # so a save, report, proposal or staff action cannot leave stale eligibility.
    history = with_deletion_history(Project.objects.with_opening_history().select_related("contract"))
    project = history.get(pk=project.pk)
    policy = deletion_policy(project)
    if policy["reason"]:
        raise WorkflowConflict(policy["reason"])
    if title != project.title:
        raise ValidationError({"title": "Type the exact current project title to confirm deletion."})
    if mode != policy["mode"]:
        raise WorkflowConflict("The deletion option changed. Refresh your projects and review the new confirmation.")

    if mode == "soft":
        project.deleted_at = timezone.now()
        project.save(update_fields=["deleted_at", "updated_at"])
    else:
        try:
            project.delete()
        except ProtectedError as error:
            raise WorkflowConflict("This project has related records that prevent permanent deletion.") from error
        except IntegrityError as error:
            if getattr(getattr(error.__cause__, "diag", None), "constraint_name", None) != "skillnest_project_delete_guard":
                raise
            raise WorkflowConflict("This project needs to be retained for its history.") from error
