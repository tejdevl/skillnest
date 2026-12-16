from django.contrib import admin, messages
from django.db import transaction

from jobs.workflow import WorkflowConflict
from moderation.admin_support import ModeratorActions
from moderation.services import audit

from .models import Contract, Project, Proposal, SavedProject, WorkSubmission
from .workflow import change_project_status


class HistoryAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in (*self.model._meta.fields, *self.model._meta.many_to_many)]


@admin.register(Project)
class ProjectAdmin(ModeratorActions, HistoryAdmin):
    list_display = ("title", "owner", "category", "status", "proposal_deadline", "created_at", "deleted_at")
    list_filter = ("status", "currency", ("deleted_at", admin.EmptyFieldListFilter))
    search_fields = ("title", "category", "owner__email")
    list_select_related = ("owner",)
    actions = ("cancel_projects", "archive_projects")

    def transition(self, request, queryset, status):
        reason = self.action_reason(request)
        if not reason:
            return
        changed = 0
        for pk in queryset.values_list("pk", flat=True):
            try:
                with transaction.atomic():
                    project = Project.objects.select_for_update().get(pk=pk)
                    previous = project.status
                    change_project_status(project, status)
                    audit(request.user, "listing_status", "project", pk, reason, {"status": previous}, {"status": status})
                    changed += 1
            except WorkflowConflict:
                continue
        self.message_user(
            request, f"Updated {changed} of {queryset.count()} selected projects.",
            messages.SUCCESS if changed else messages.WARNING,
        )

    @admin.action(description="Cancel eligible projects", permissions=["moderate"])
    def cancel_projects(self, request, queryset):
        self.transition(request, queryset, Project.Status.CANCELLED)

    @admin.action(description="Archive eligible projects", permissions=["moderate"])
    def archive_projects(self, request, queryset):
        self.transition(request, queryset, Project.Status.ARCHIVED)


@admin.register(Proposal)
class ProposalAdmin(HistoryAdmin):
    list_display = ("id", "project", "applicant", "bid_amount", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("project__title", "applicant__email")
    list_select_related = ("project", "applicant")


@admin.register(Contract)
class ContractAdmin(HistoryAdmin):
    list_display = ("id", "project", "proposal", "status", "created_at", "completed_at")
    list_filter = ("status",)
    search_fields = ("project__title", "proposal__applicant__email")
    list_select_related = ("project", "proposal__project")


@admin.register(WorkSubmission)
class WorkSubmissionAdmin(HistoryAdmin):
    list_display = ("id", "contract", "status", "created_at", "reviewed_at")
    list_filter = ("status",)
    list_select_related = ("contract__project",)


@admin.register(SavedProject)
class SavedProjectAdmin(HistoryAdmin):
    list_display = ("id", "user", "project", "created_at")
    search_fields = ("project__title", "user__email")
    list_select_related = ("project", "user")
