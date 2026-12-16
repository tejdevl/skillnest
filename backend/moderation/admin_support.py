from django import forms
from django.contrib import messages
from django.contrib.admin import ModelAdmin, helpers

from .services import authorized, model_permission


class ModerationActionForm(helpers.ActionForm):
    moderation_reason = forms.CharField(required=False, max_length=1000, label="Reason for bulk action")


class ModeratorActions:
    action_form = ModerationActionForm

    def has_moderate_permission(self, request):
        return authorized(request.user, model_permission(self.model, "change"), "moderation.moderate_content")

    def action_reason(self, request):
        form = forms.CharField(max_length=1000)
        try:
            return form.clean(request.POST.get("moderation_reason"))
        except forms.ValidationError:
            self.message_user(request, "Enter a reason of up to 1,000 characters for this action.", messages.ERROR)
            return None


class ReadOnlyModerationAdmin(ModelAdmin):
    def has_view_permission(self, request, obj=None):
        return authorized(request.user, model_permission(self.model, "view"))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
