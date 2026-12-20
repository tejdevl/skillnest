from django.db import connection, transaction
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from accounts.models import User
from companies.models import Company
from freelancing.models import Project
from jobs.models import Job
from jobs.workflow import WorkflowConflict, lock_job
from reviews.models import Review

from .models import AuditLog, Report, ReportTarget


CONTENT_MODELS = {
    ReportTarget.COMPANY: Company,
    ReportTarget.JOB: Job,
    ReportTarget.PROJECT: Project,
    ReportTarget.REVIEW: Review,
}


def model_permission(model, verb):
    return f"{model._meta.app_label}.{verb}_{model._meta.model_name}"


def authorized(user, *permissions):
    return user.is_active and user.is_staff and user.has_perms(permissions)


def require(user, *permissions):
    if not authorized(user, *permissions):
        raise PermissionDenied("You do not have permission for this action.")


def audit(actor, action, target_kind, target_id, reason, before, after):
    AuditLog.objects.create(
        actor=actor, action=action, target_kind=target_kind, target_id=target_id,
        reason=reason, before=before, after=after,
    )


def lock_owner_changes():
    # Django admin and the platform API must serialize changes to the owner set.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [86312011])


def losing_last_owner(target, *, active, staff, superuser):
    return (
        target.is_active and target.is_staff and target.is_superuser and not (active and staff and superuser)
        and not User.objects.filter(is_active=True, is_staff=True, is_superuser=True).exclude(pk=target.pk).exists()
    )


def project_history(projects):
    from freelancing.deletion import with_deletion_history

    return with_deletion_history(projects.with_opening_history().select_related("contract")).annotate(
        pending_report=Exists(Report.objects.filter(project_id=OuterRef("pk"), status=Report.Status.PENDING))
    )


def can_release_project(project):
    return (project.staff_cancelled and project.status == Project.Status.CANCELLED
            and not project.is_moderated and project.deleted_at is None and not project.pending_report
            and not project.has_unresolved_bids and not hasattr(project, "contract"))


def lock_content(kind, pk):
    if kind == ReportTarget.JOB:
        return lock_job(Job.objects.all(), pk)
    return get_object_or_404(CONTENT_MODELS[kind].objects.select_for_update(no_key=True), pk=pk)


@transaction.atomic
def change_content(actor, kind, pk, hidden, reason):
    require(actor, "moderation.moderate_content", model_permission(CONTENT_MODELS[kind], "change"))
    target = lock_content(kind, pk)
    if target.is_moderated != hidden:
        target.is_moderated = hidden
        target.save(update_fields=["is_moderated"] if kind == ReportTarget.REVIEW else ["is_moderated", "updated_at"])
        audit(actor, "content_visibility", kind, pk, reason, {"hidden": not hidden}, {"hidden": hidden})
    return target


@transaction.atomic
def verify_company(actor, pk, verified, reason):
    require(actor, "companies.change_company", "companies.verify_company")
    company = lock_content(ReportTarget.COMPANY, pk)
    if company.is_verified != verified:
        company.is_verified = verified
        company.save(update_fields=["is_verified", "updated_at"])
        audit(actor, "company_verification", ReportTarget.COMPANY, pk, reason,
              {"verified": not verified}, {"verified": verified})
    return company


@transaction.atomic
def change_account_status(actor, pk, active, reason, *, allow_privileged=False):
    privileged = allow_privileged and actor.is_superuser
    if privileged:
        lock_owner_changes()
        if not User.objects.filter(pk=actor.pk, is_active=True, is_staff=True, is_superuser=True).exists():
            raise PermissionDenied("An active platform owner is required.")
    else:
        require(actor, "accounts.change_user", "moderation.manage_account_status")
    target = get_object_or_404(User.objects.select_for_update(no_key=True), pk=pk)
    if target.pk == actor.pk or (
        not privileged
        and (target.is_staff or target.is_superuser or target.groups.exists() or target.user_permissions.exists())
    ):
        raise PermissionDenied("Only ordinary accounts can be changed here.")
    if losing_last_owner(target, active=active, staff=target.is_staff, superuser=target.is_superuser):
        raise WorkflowConflict("At least one active superuser must remain.")
    if active and AuditLog.retirement(pk).exists():
        raise WorkflowConflict("Retired accounts cannot be reactivated.")
    if target.is_active != active:
        target.is_active = active
        target.session_version += 1
        target.save(update_fields=["is_active", "session_version"])
        audit(actor, "account_status", "user", pk, reason, {"active": not active}, {"active": active})
    return target


@transaction.atomic
def resolve_report(actor, pk, action, reason):
    require(actor, "moderation.view_report", "moderation.change_report")
    report = get_object_or_404(Report.objects.select_for_update(), pk=pk)
    if report.status != Report.Status.PENDING:
        raise WorkflowConflict("This report already has a final decision.")
    if report.reporter_id == actor.pk:
        raise PermissionDenied("Another moderator must resolve your own report.")
    if action == "hide":
        if report.target_kind not in CONTENT_MODELS:
            raise WorkflowConflict("Messages stay in participant history. Use resolve or dismiss for this report.")
        change_content(actor, report.target_kind, report.target_id, True, reason)
    report.status = Report.Status.DISMISSED if action == "dismiss" else Report.Status.RESOLVED
    report.resolved_by = actor
    report.resolved_at = timezone.now()
    report.resolution_reason = reason
    report.save(update_fields=["status", "resolved_by", "resolved_at", "resolution_reason"])
    audit(
        actor, "report_resolution", "report", pk, reason, {"status": Report.Status.PENDING},
        {"status": report.status, "action": action, "target_kind": report.target_kind, "target_id": report.target_id},
    )
    return report
