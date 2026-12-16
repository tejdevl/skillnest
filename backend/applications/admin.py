from django.contrib import admin

from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("job", "applicant", "status", "created_at")
    list_filter = ("status",)
    list_select_related = ("job", "applicant")
    search_fields = ("job__title", "applicant__email")
    fields = readonly_fields = ("job", "applicant", "status", "cover_letter", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
