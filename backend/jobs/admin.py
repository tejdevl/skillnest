from django.contrib import admin, messages
from django.db import transaction
from rest_framework.exceptions import APIException

from moderation.admin_support import ModeratorActions
from moderation.services import audit

from .models import Job, SavedJob
from .workflow import change_job_status, lock_job


@admin.register(Job)
class JobAdmin(ModeratorActions, admin.ModelAdmin):
    list_display = ("title", "company", "status", "deadline", "created_at")
    list_filter = ("status", "work_mode", "employment_type", "company__is_active")
    list_select_related = ("company",)
    search_fields = ("title", "company__name")
    actions = ("close_jobs", "archive_jobs")

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in (*Job._meta.fields, *Job._meta.many_to_many) if field.name != "id")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def move_jobs(self, request, queryset, status):
        reason = self.action_reason(request)
        if not reason:
            return
        changed = 0
        for pk in queryset.order_by("pk").values_list("pk", flat=True):
            try:
                with transaction.atomic():
                    job = lock_job(Job.objects.all(), pk)
                    previous = job.status
                    change_job_status(job, status)
                    audit(request.user, "listing_status", "job", pk, reason, {"status": previous}, {"status": status})
            except APIException:
                continue
            changed += 1
        self.message_user(request, f"Updated {changed} eligible jobs.", messages.INFO)

    @admin.action(description="Close selected published jobs", permissions=["moderate"])
    def close_jobs(self, request, queryset):
        self.move_jobs(request, queryset, Job.Status.CLOSED)

    @admin.action(description="Archive selected draft or closed jobs", permissions=["moderate"])
    def archive_jobs(self, request, queryset):
        self.move_jobs(request, queryset, Job.Status.ARCHIVED)


@admin.register(SavedJob)
class SavedJobAdmin(admin.ModelAdmin):
    list_display = ("job", "member", "created_at")
    list_select_related = ("job", "member")
    search_fields = ("job__title", "member__email")
    readonly_fields = ("job", "member", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
