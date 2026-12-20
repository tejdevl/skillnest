from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission

from accounts.models import User
from companies.models import Company
from moderation.models import AuditLog, ReportTarget

from .models import Job, today


class IsMember(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.MEMBER


class WorkflowConflict(APIException):
    status_code = 409


def lock_job(queryset, pk):
    # Company archive and job/application mutations take locks in this order.
    company_ids = queryset.filter(pk=pk).values("company_id")
    company = get_object_or_404(Company.objects.select_for_update(), pk__in=company_ids)
    job = get_object_or_404(queryset.select_for_update(of=("self",)), pk=pk, company=company)
    job.company = company
    return job


def change_job_status(job, status):
    if status not in job.status_options():
        raise WorkflowConflict("This job cannot move to the requested status.")
    if status == Job.Status.PUBLISHED and job.deadline < today():
        raise WorkflowConflict("Set a deadline of today or later before publishing.")
    job.set_status(status)


def can_reopen_job(job):
    return (job.company.is_active and not job.company.is_moderated and not job.is_moderated
            and (job.status == Job.Status.CLOSED or (job.status == Job.Status.PUBLISHED and job.deadline < today())))


def reopen_job(job, deadline):
    # Called with the company and job locked, in the same order as applications.
    if not can_reopen_job(job):
        raise WorkflowConflict("Only closed or expired jobs at active, unmoderated companies can reopen.")
    deadline = deadline or job.deadline
    if deadline < today():
        raise WorkflowConflict("Set an application deadline of today or later.")
    if deadline != job.deadline:
        job.deadline = deadline
        job.save(update_fields=["deadline", "updated_at"])
    if job.status == Job.Status.CLOSED:
        change_job_status(job, Job.Status.PUBLISHED)


def staff_job_archives(job_id):
    return AuditLog.outstanding(
        ReportTarget.JOB, job_id, "listing_status", "job_release", after__status=Job.Status.ARCHIVED,
    )


def job_restore_block(job, *, platform_owner=False):
    if job.status != Job.Status.ARCHIVED:
        return "Only archived jobs can be unarchived."
    if not job.company.is_active:
        return "Restore the company before unarchiving this job."
    if job.is_moderated or job.company.is_moderated:
        return "This job is hidden by staff moderation and cannot be unarchived."
    staff_archived = job.staff_archived if hasattr(job, "staff_archived") else staff_job_archives(job.pk).exists()
    if staff_archived and not platform_owner:
        return "A job archived by staff cannot be unarchived by its owner."
    return None


def restore_job(job, *, platform_owner=False):
    if reason := job_restore_block(job, platform_owner=platform_owner):
        raise WorkflowConflict(reason)
    # Older records may have applications even when publication time was never recorded.
    status = Job.Status.CLOSED if job.published_at or job.applications.exists() else Job.Status.DRAFT
    job.set_status(status)
