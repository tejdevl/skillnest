from django.contrib import admin

from .admin_support import ReadOnlyModerationAdmin
from .models import Announcement, AuditLog, Report


@admin.register(Report)
class ReportAdmin(ReadOnlyModerationAdmin):
    fields = (
        "reporter_id", "target_kind", "target_id", "reason", "status", "created_at", "resolved_by_id",
        "resolution_reason", "resolved_at",
    )
    readonly_fields = fields
    list_display = ("id", "target_kind", "target_id", "status", "created_at")
    list_filter = ("target_kind", "status")


@admin.register(AuditLog)
class AuditAdmin(ReadOnlyModerationAdmin):
    fields = ("actor_id", "action", "target_kind", "target_id", "reason", "before", "after", "created_at")
    readonly_fields = fields
    list_display = ("created_at", "action", "target_kind", "target_id", "actor_id")
    list_filter = ("action", "target_kind")
    search_fields = ("reason", "action", "target_kind", "=target_id")


@admin.register(Announcement)
class AnnouncementAdmin(ReadOnlyModerationAdmin):
    readonly_fields = ("title", "body", "is_published", "created_at", "updated_at")
    list_display = ("title", "is_published", "updated_at")
    list_filter = ("is_published",)
    search_fields = ("title", "body")

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_view_permission(request, obj)
