from django.contrib.admin.models import LogEntry
from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordError
from django.db import transaction
from django.db.models import PROTECT, ProtectedError
from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from accounts.models import User
from accounts.avatars import remove_avatar
from companies.images import remove_unreferenced_company_images
from companies.models import Company
from companies.views import has_dependent_records
from config.serializers import TextField
from jobs.models import Job
from jobs.workflow import WorkflowConflict, lock_job
from .models import AuditLog
from .serializers import ReasonInput
from .services import audit, lock_owner_changes, losing_last_owner


def deletion_dependencies(target):
    # Include hidden reverse relations (messages, moderation and audit records).
    # Only return counts, never identifying data from those records.
    counts = {}
    for relation in target._meta.get_fields(include_hidden=True):
        if not relation.auto_created or relation.concrete or not (relation.one_to_many or relation.one_to_one):
            continue
        model = relation.related_model
        if relation.on_delete != PROTECT and model not in (Company, LogEntry):
            continue
        field = relation.field
        count = model._base_manager.filter(**{field.name: target}).count()
        if count:
            name = {Company: "companies", LogEntry: "Django admin entries", AuditLog: "audit entries"}.get(
                model, model._meta.verbose_name_plural
            )
            label = f"{name} ({field.verbose_name})"
            counts[label] = count
    return counts


def describe_dependencies(counts):
    return "Protected records: " + ", ".join(f"{name}: {count}" for name, count in counts.items()) + "."


class AccountAction(ReasonInput):
    new_password = TextField(max_length=128, trim_whitespace=False, write_only=True, required=False)
    new_password_confirm = TextField(max_length=128, trim_whitespace=False, write_only=True, required=False)
    action = serializers.ChoiceField(choices=("promote", "revoke", "delete", "retire", "unretire"))
    email = TextField(max_length=254, required=False, trim_whitespace=False)


class DeleteListingInput(ReasonInput):
    title = TextField(max_length=150, trim_whitespace=False)


class OwnerWriteThrottle(UserRateThrottle):
    scope = "owner_confirmation"
    rate = "30/min"


class OwnerActions:
    parser_classes = [JSONParser]

    def get_throttles(self):
        return [] if self.request.method in permissions.SAFE_METHODS else [OwnerWriteThrottle()]

    @transaction.atomic
    def dispatch(self, *args, **kwargs):
        # DRF handles exceptions inside dispatch, so roll back error responses too.
        response = super().dispatch(*args, **kwargs)
        if response.status_code >= 400:
            transaction.set_rollback(True)
        return response

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method in permissions.SAFE_METHODS:
            return
        password = request.data.pop("current_password", None) if isinstance(request.data, dict) else None
        actor = request.user
        if not isinstance(password, str) or not password or len(password) > 1024 or not check_password(password, actor.password):
            raise PermissionDenied("Confirm your current password to continue.")
        lock_owner_changes()
        # Recheck the session after waiting for concurrent privilege changes.
        if not User.objects.select_for_update(no_key=True).filter(
            pk=actor.pk, is_active=True, is_staff=True, is_superuser=True,
            session_version=actor.session_version, password=actor.password,
        ).exists():
            raise PermissionDenied("Your administrator session has changed. Sign in again.")

    def account_profile(self, request, pk):
        user = get_object_or_404(User.objects.select_related("profile"), pk=pk)
        profile = getattr(user, "profile", None)
        return Response({
            "Deletion restrictions": describe_dependencies(blockers) if (blockers := deletion_dependencies(user)) else "No protected records",
            "Joined": user.date_joined.date(), "Role": user.get_role_display(),
            "Headline": profile.headline if profile else "", "Location": profile.location if profile else "",
            "About": profile.bio if profile else "", "Education": profile.education if profile else "",
            "Skills": ", ".join(profile.skills.values_list("name", flat=True)) if profile else "",
        })

    def account_manage(self, request, pk):
        serializer = AccountAction(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        target = get_object_or_404(User.objects.select_for_update(), pk=pk)
        if pk == request.user.pk:
            raise PermissionDenied("You cannot change your own access or remove your account.")
        action = data["action"]
        if action != "unretire" and {"new_password", "new_password_confirm"}.intersection(data):
            raise ValidationError({"detail": "A new password is only accepted for unretirement."})
        if losing_last_owner(target, active=False, staff=False, superuser=False):
            raise WorkflowConflict("At least one active superuser must remain.")
        before = {"staff": target.is_staff, "superuser": target.is_superuser, "active": target.is_active}
        if action in {"promote", "revoke"}:
            promote = action == "promote"
            if promote == target.is_superuser:
                raise WorkflowConflict("The administrator status has already changed.")
            if promote and (not target.is_active or not target.has_usable_password() or target.role not in User.Role.values):
                raise WorkflowConflict("Promotion requires an active member or recruiter with a usable password.")
            target.is_staff = target.is_superuser = promote
            target.session_version += 1
            target.save(update_fields=["is_staff", "is_superuser", "session_version"])
            after = {"staff": promote, "superuser": promote}
            event = "account_permissions"
        else:
            if data.get("email") != target.email:
                raise ValidationError({"detail": "Type the exact current email address."})
            if target.is_superuser or target.is_staff or target.groups.exists() or target.user_permissions.exists():
                raise WorkflowConflict("Remove administrative privileges and assigned permissions first.")
            if action == "unretire":
                if target.is_active or not AuditLog.retirement(pk).exists():
                    raise WorkflowConflict("Only retired accounts can be unretired.")
                password = data.get("new_password")
                if not password or password != data.get("new_password_confirm"):
                    raise ValidationError({"detail": "Enter and confirm a new account password."})
                if check_password(password, request.user.password):
                    raise ValidationError({"detail": "Use a different password from your administrator password."})
                try:
                    validate_password(password, user=target)
                except PasswordError as exc:
                    raise ValidationError({"detail": " ".join(exc.messages)}) from exc
                target.set_password(password)
                target.is_active = True
                target.session_version += 1
                target.save(update_fields=["is_active", "password", "session_version"])
                event, after = "account_unretired", {"active": True}
            elif action == "retire":
                if AuditLog.retirement(pk).exists():
                    raise WorkflowConflict("This account is already retired.")
                target.is_active = False
                target.set_unusable_password()
                target.session_version += 1
                target.save(update_fields=["is_active", "password", "session_version"])
                event, after = "account_retired", {"active": False}
            else:
                if blockers := deletion_dependencies(target):
                    raise WorkflowConflict(describe_dependencies(blockers) + " Keep the account retired to preserve history.")
                avatar = target.profile.avatar if hasattr(target, "profile") else None
                try:
                    target.delete()
                except ProtectedError as exc:
                    raise WorkflowConflict("Protected records changed. Review the profile before retrying.") from exc
                if avatar:
                    transaction.on_commit(lambda: remove_avatar(avatar.storage, avatar.name), robust=True)
                event, after = "account_deletion", {"mode": "permanent"}
        audit(request.user, event, "user", pk, data["reason"], before, after)
        return Response(after)

    def listing_delete(self, request, kind, pk):
        serializer = DeleteListingInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if kind == "company":
            item = get_object_or_404(Company.objects.select_for_update(), pk=pk)
            if item.is_active or item.is_moderated:
                raise WorkflowConflict("Archive the company and resolve moderation before deletion.")
            if blockers := deletion_dependencies(item):
                raise WorkflowConflict(describe_dependencies(blockers))
            if has_dependent_records(item):
                raise WorkflowConflict("This company has dependent records and must remain archived.")
            title = item.name
            storage, slug = item.logo.storage, item.slug
        elif kind == "job":
            item = lock_job(Job.objects.all(), pk)
            if item.status != Job.Status.ARCHIVED or item.is_moderated or item.company.is_moderated:
                raise WorkflowConflict("Archive the job and resolve moderation before deletion.")
            if blockers := deletion_dependencies(item):
                raise WorkflowConflict(describe_dependencies(blockers))
            title = item.title
        else:
            raise NotFound()
        if title != data["title"]:
            raise ValidationError({"detail": "Type the exact current name or title."})
        try:
            item.delete()
        except ProtectedError as exc:
            raise WorkflowConflict("Protected records prevent deletion. Keep this listing archived.") from exc
        if kind == "company":
            transaction.on_commit(lambda: remove_unreferenced_company_images(Company.objects, storage, slug), robust=True)
        audit(request.user, kind + "_deletion", kind, pk, data["reason"], {"title": title}, {"mode": "permanent"})
        return Response({"mode": "permanent"})

