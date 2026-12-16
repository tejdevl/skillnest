from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction

from moderation.services import audit, authorized, change_account_status, lock_owner_changes, losing_last_owner

from .models import User


class AccountCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("email", "role")


class AccountChangeForm(UserChangeForm):
    moderation_reason = forms.CharField(max_length=1000, required=False, label="Account status reason")

    class Meta(UserChangeForm.Meta):
        model = User

    def clean(self):
        cleaned = super().clean()
        if "is_active" in self.changed_data and not cleaned.get("moderation_reason"):
            self.add_error("moderation_reason", "Enter a reason for changing account status.")
        privilege_fields = {"is_active", "is_staff", "is_superuser"}
        if self.instance.pk and privilege_fields.intersection(self.changed_data):
            lock_owner_changes()
            current = User.objects.get(pk=self.instance.pk)
            prospective = {field: cleaned.get(field, getattr(current, field)) for field in privilege_fields}
            if prospective["is_superuser"] and not prospective["is_staff"]:
                self.add_error("is_staff", "Superusers must also have staff access.")
            if losing_last_owner(current, active=prospective["is_active"], staff=prospective["is_staff"],
                                 superuser=prospective["is_superuser"]):
                self.add_error(None, "At least one active superuser must remain.")
            if {"is_staff", "is_superuser"}.intersection(self.changed_data) and not cleaned.get("moderation_reason"):
                self.add_error("moderation_reason", "Enter a reason for changing permissions.")
        return cleaned


@admin.register(User)
class AccountAdmin(UserAdmin):
    form = AccountChangeForm
    add_form = AccountCreationForm
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "role", "is_staff")
    list_filter = ("role", "is_staff", "is_superuser", "is_active", "groups")
    search_fields = ("email", "first_name", "last_name")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("first_name", "last_name", "role")}),
        ("Permissions", {"fields": (
            "is_active", "moderation_reason", "is_staff", "is_superuser", "groups", "user_permissions",
        )}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "role", "usable_password", "password1", "password2")}),
    )

    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if not request.user.is_superuser and obj and (
            obj.is_staff or obj.is_superuser or obj.groups.exists() or obj.user_permissions.exists()
        ):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        readonly = ["last_login", "date_joined"]
        if not request.user.is_superuser:
            readonly.extend(["email", "password", "role", "is_staff", "is_superuser", "groups", "user_permissions"])
        if obj.pk == request.user.pk or not authorized(request.user, "accounts.change_user", "moderation.manage_account_status"):
            readonly.append("is_active")
        if request.user.is_superuser and obj.pk == request.user.pk:
            readonly.extend(["is_staff", "is_superuser"])
        return readonly

    def user_change_password(self, request, id, form_url=""):
        if not request.user.is_superuser:
            raise PermissionDenied
        return super().user_change_password(request, id, form_url)

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if not change:
            return super().save_model(request, obj, form, change)
        if "is_active" in form.changed_data:
            changed = change_account_status(
                request.user, obj.pk, obj.is_active, form.cleaned_data["moderation_reason"], allow_privileged=True,
            )
            obj.session_version = changed.session_version
        fields = set(form.changed_data) & {"email", "first_name", "last_name", "role", "is_staff", "is_superuser"}
        if fields:
            privileges = fields & {"is_staff", "is_superuser"}
            if privileges:
                before = User.objects.filter(pk=obj.pk).values(*privileges).get()
                audit(request.user, "account_permissions", "user", obj.pk, form.cleaned_data["moderation_reason"],
                      before, {field: getattr(obj, field) for field in privileges})
            obj.save(update_fields=fields)


admin.site.unregister(Group)


@admin.register(Group)
class TrustedGroupAdmin(GroupAdmin):
    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(request, obj)
