from django.contrib import admin

from moderation.admin_support import ReadOnlyModerationAdmin

from .models import Review


@admin.register(Review)
class ReviewAdmin(ReadOnlyModerationAdmin):
    fields = ("contract_id", "reviewer_id", "recipient_id", "rating", "feedback", "is_moderated", "created_at")
    readonly_fields = fields
    list_display = ("id", "contract_id", "rating", "is_moderated", "created_at")
    list_filter = ("rating", "is_moderated")
