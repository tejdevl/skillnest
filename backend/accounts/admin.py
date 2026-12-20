from django import forms
from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import ProtectedError
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from moderation.models import AuditLog
from moderation.services import audit, authorized, change_account_status, lock_owner_changes, losing_last_owner

from .models import User


@receiver(pre_delete, sender=LogEntry)
def protect_admin_history(sender, instance, origin, **kwargs):
    # Prevent Django issuing a bulk DELETE even for an empty admin history.
    # The runtime role has SELECT and INSERT privileges only on this table.
    if isinstance(origin, User) or getattr(origin, "model", None) is User:
        raise ProtectedError("Preserve administrative history.", [instance])


class AccountCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("email", "role")


class AccountChangeForm(UserChangeForm):
    current_password = forms.CharField(strip=False, required=False, widget=forms.PasswordInput, label="Your current password")
    moderation_reason = forms.CharField(max_length=1000, required=False, label="Account status reason")

    class Meta(UserChangeForm.Meta):
        model = User

    def clean(self):
        cleaned = super().clean()
        sensitive = {"is_active", "is_staff", "groups", "user_permissions", "role", "email"}
        if sensitive.intersection(self.changed_data):
            lock_owner_changes()
            actor = User.objects.select_for_update().get(pk=self.actor.pk)
            if (not actor.is_active or not actor.is_staff or actor.session_version != self.actor.session_version
                    or not actor.check_password(cleaned.get("current_password") or "")):
                self.add_error("current_password", "Confirm your current password.")
            if not cleaned.get("moderation_reason"):
                self.add_error("moderation_reason", "Enter a reason for changing access.")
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
            "is_active", "moderation_reason", "current_password", "is_staff", "is_superuser", "groups", "user_permissions",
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

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj:
            form.actor = request.user
        return form

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        readonly = ["last_login", "date_joined", "is_superuser"]
        if AuditLog.objects.filter(action="account_retired", target_kind="user", target_id=obj.pk).exists():
            readonly.extend(["is_active", "is_staff", "groups", "user_permissions"])
        if not request.user.is_superuser:
            readonly.extend(["email", "password", "role", "is_staff", "is_superuser", "groups", "user_permissions"])
        if obj.pk == request.user.pk or not authorized(request.user, "accounts.change_user", "moderation.manage_account_status"):
            readonly.append("is_active")
        if request.user.is_superuser and obj.pk == request.user.pk:
            readonly.append("is_staff")
        return tuple(dict.fromkeys(readonly))

    change_user_password_template = "accounts/confirm_password_change.html"

    @transaction.atomic
    def user_change_password(self, request, id, form_url=""):
        if not request.user.is_superuser:
            raise PermissionDenied
        if request.method == "POST":
            lock_owner_changes()
            actor = User.objects.select_for_update().get(pk=request.user.pk)
            if (not actor.is_active or not actor.is_superuser or not actor.is_staff
                    or actor.session_version != request.user.session_version
                    or not actor.check_password(request.POST.get("current_password", ""))):
                raise PermissionDenied
            target = User.objects.select_for_update().filter(pk=id).first()
            if (not target or AuditLog.objects.filter(action="account_retired", target_kind="user", target_id=id).exists()
                    or (target.is_superuser and request.POST.get("usable_password") == "false")):
                raise PermissionDenied
        response = super().user_change_password(request, id, form_url)
        if request.method == "POST" and response.status_code == 302:
            target.refresh_from_db()
            target.session_version += 1
            target.save(update_fields=["session_version"])
            audit(actor, "account_credentials", "user", target.pk, "Django admin password change", {}, {})
        return response

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if not change:
            return super().save_model(request, obj, form, change)
        if set(form.changed_data) & {"is_staff", "role", "email", "groups", "user_permissions"}:
            current = User.objects.select_for_update().get(pk=obj.pk)
            if current.is_superuser and not obj.is_staff:
                raise PermissionDenied
            obj.session_version = current.session_version + 1
            obj.save(update_fields=["session_version"])
            audit(request.user, "account_permissions", "user", obj.pk, form.cleaned_data["moderation_reason"],
                  {}, {"fields": sorted(set(form.changed_data) & {"is_staff", "role", "email", "groups", "user_permissions"})})
        if "is_active" in form.changed_data:
            changed = change_account_status(
                request.user, obj.pk, obj.is_active, form.cleaned_data["moderation_reason"], allow_privileged=True,
            )
            obj.session_version = changed.session_version
        fields = set(form.changed_data) & {"email", "first_name", "last_name", "role", "is_staff", "is_superuser"}
        if fields:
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
