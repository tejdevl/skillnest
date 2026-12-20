from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from applications.models import Application
from companies.models import Company
from config.private_views import PrivateResponseMixin
from config.serializers import TextField
from freelancing.deletion import delete_project, deletion_policy, with_deletion_history
from freelancing.models import Contract, Project, Proposal
from freelancing.workflow import change_project_status, restore_project
from jobs.models import Job
from jobs.workflow import WorkflowConflict, change_job_status, lock_job, reopen_job, restore_job, staff_job_archives
from reviews.models import Review

from .owner_actions import OwnerActions, DeleteListingInput
from .models import Announcement, Report
from .serializers import AccountStateInput, ReasonInput
from .services import audit, can_release_project, change_account_status, project_history
from .views import SearchFilter, StaffWorkspace


class IsPlatformOwner(permissions.BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return user.is_authenticated and user.is_active and user.is_staff and user.is_superuser


class AnnouncementInput(ReasonInput):
    expected_update = serializers.DateTimeField(required=False)
    title = TextField(max_length=150)
    body = TextField(max_length=2000)
    is_published = serializers.BooleanField()


class AnnouncementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Announcement
        fields = ("id", "title", "body", "is_published", "created_at", "updated_at")


class PublicAnnouncements(PrivateResponseMixin, generics.GenericAPIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        items = Announcement.objects.filter(is_published=True)[:3]
        return Response(AnnouncementSerializer(items, many=True).data)


class LifecycleInput(ReasonInput):
    deadline = serializers.DateField(required=False)
    title = TextField(max_length=150, trim_whitespace=False, required=False)
    proposal_deadline = serializers.DateField(required=False)
    action = serializers.ChoiceField(choices=("close", "cancel", "archive", "restore", "reopen", "release"))


HISTORY = {
    "applications": (Application, "job__title", "applicant_id"),
    "proposals": (Proposal, "project__title", "applicant_id"),
    "contracts": (Contract, "project__title", "proposal__applicant_id"),
}


class PlatformWorkspace(OwnerActions, StaffWorkspace):
    permission_classes = [IsPlatformOwner]

    def stats(self, request):
        response = super().stats(request)
        for label, model, counts in (
            ("applications", Application, {"applied": Q(status=Application.Status.APPLIED)}),
            ("proposals", Proposal, {"submitted": Q(status=Proposal.Status.SUBMITTED)}),
            ("reviews", Review, {"hidden": Q(is_moderated=True)}),
            ("reports", Report, {"pending": Q(status=Report.Status.PENDING)}),
            ("announcements", Announcement, {"published": Q(is_published=True)}),
        ):
            response.data[label] = model.objects.aggregate(total=Count("pk"), **{
                key: Count("pk", filter=predicate) for key, predicate in counts.items()
            })
        return response

    def account_status(self, request, pk):
        serializer = AccountStateInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = change_account_status(request.user, pk, allow_privileged=True, **serializer.validated_data)
        return Response({"id": account.pk, "is_active": account.is_active})

    def history(self, request, kind):
        if kind not in HISTORY:
            raise NotFound()
        model, title_field, member_field = HISTORY[kind]

        class HistoryFilter(SearchFilter):
            status = serializers.ChoiceField(choices=model.Status.choices, required=False)

        serializer = HistoryFilter(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        filters = dict(serializer.validated_data)
        term = filters.pop("search", "")
        details = {
            "applications": {"Company": "job__company__name", "Job ID": "job_id", "Job status": "job__status",
                             "Updated": "updated_at"},
            "proposals": {"Project ID": "project_id", "Project status": "project__status", "Bid": "bid_amount",
                          "Currency": "project__currency", "Days": "duration_days", "Updated": "updated_at"},
            "contracts": {"Project ID": "project_id", "Proposal ID": "proposal_id", "Owner ID": "project__owner_id",
                          "Days": "proposal__duration_days", "Completed": "completed_at"},
        }[kind]
        records = model.objects.filter(**filters, **{title_field + "__icontains": term}).values(
            "id", "status", "created_at", title_field, member_field, *details.values(),
        )
        return self.paged(records, lambda item: {
            "id": item["id"], "title": item[title_field], "member_id": item[member_field],
            "details": {label: item[field] for label, field in details.items()},
            "status": item["status"], "created_at": item["created_at"],
        })

    @transaction.atomic
    def project_delete(self, request, pk):
        serializer = DeleteListingInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = get_object_or_404(Project.objects.select_for_update(), pk=pk)
        project = with_deletion_history(Project.objects.with_opening_history().select_related("contract")).get(pk=pk)
        policy = deletion_policy(project)
        if policy["reason"]:
            raise WorkflowConflict(policy["reason"])
        title = serializer.validated_data["title"]
        delete_project(project, title=title, mode=policy["mode"])
        audit(request.user, "project_deletion", "project", pk, serializer.validated_data["reason"],
              {"title": title}, {"mode": policy["mode"]})
        return Response({"mode": policy["mode"]})

    @transaction.atomic
    def lifecycle(self, request, kind, pk):
        serializer = LifecycleInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]
        for field, expected in (("deadline", ("job", "reopen")), ("proposal_deadline", ("project", "reopen")),
                                ("title", ("project", "release"))):
            if field in serializer.validated_data and (kind, action) != expected:
                raise ValidationError({"detail": f"Unexpected field for this action: {field}."})
        reason = serializer.validated_data["reason"]
        if kind == "company" and action in {"archive", "restore"}:
            item = get_object_or_404(Company.objects.select_for_update(), pk=pk)
            previous = item.is_active
            item.is_active = action == "restore"
            if previous != item.is_active:
                item.save(update_fields=["is_active", "updated_at"])
                audit(request.user, "company_availability", kind, pk, reason, {"active": previous}, {"active": item.is_active})
            return Response({"active": item.is_active})

        if kind == "job" and action in {"close", "archive", "restore", "reopen"}:
            item = lock_job(Job.objects.all(), pk)
            previous = item.status
            if action == "reopen":
                old = item.deadline.isoformat()
                reopen_job(item, serializer.validated_data.get("deadline"))
                audit(request.user, "listing_status", kind, pk, reason,
                      {"status": previous, "deadline": old}, {"status": item.status, "deadline": item.deadline.isoformat()})
                return Response({"status": item.status, "deadline": item.deadline})
            if action == "restore":
                restore_job(item, platform_owner=True)
                if staff_job_archives(pk).exists():
                    audit(request.user, "job_release", kind, pk, reason, {"staff_archived": True}, {"staff_archived": False})
            else:
                change_job_status(item, Job.Status.CLOSED if action == "close" else Job.Status.ARCHIVED)
        elif kind == "project" and action in {"cancel", "archive", "restore", "reopen", "release"}:
            item = get_object_or_404(Project.objects.not_deleted().select_for_update(), pk=pk)
            previous = item.status
            if action == "release":
                item = project_history(Project.objects.not_deleted()).get(pk=pk)
                if serializer.validated_data.get("title") != item.title:
                    raise ValidationError({"detail": "Type the exact project title."})
                if not can_release_project(item):
                    raise WorkflowConflict("Release requires a staff cancellation with no moderation hold, pending report, contract or unresolved bid.")
                audit(request.user, "project_release", kind, pk, reason, {"staff_cancelled": True}, {"staff_cancelled": False})
                return Response({"status": item.status})
            if action == "restore":
                restore_project(item)
            elif action == "reopen":
                if item.status not in {Project.Status.CANCELLED, Project.Status.OPEN}:
                    raise WorkflowConflict("Only cancelled or expired open projects can be reopened.")
                deadline = serializer.validated_data.get("proposal_deadline")
                if not deadline:
                    raise ValidationError({"detail": "Enter a new proposal deadline."})
                old = item.proposal_deadline.isoformat()
                change_project_status(item, Project.Status.OPEN, deadline)
                audit(request.user, "listing_status", kind, pk, reason,
                      {"status": previous, "proposal_deadline": old},
                      {"status": item.status, "proposal_deadline": deadline.isoformat()})
                return Response({"status": item.status})
            else:
                change_project_status(item, Project.Status.CANCELLED if action == "cancel" else Project.Status.ARCHIVED)
        else:
            raise WorkflowConflict("This action is unavailable for the selected listing type.")
        audit(request.user, "listing_status", kind, pk, reason, {"status": previous}, {"status": item.status})
        return Response({"status": item.status})

    def announcements(self, request):
        class AnnouncementFilter(SearchFilter):
            published = serializers.BooleanField(required=False, source="is_published")

        serializer = AnnouncementFilter(data=request.query_params.dict())
        serializer.is_valid(raise_exception=True)
        filters = dict(serializer.validated_data)
        term = filters.pop("search", "")
        queryset = Announcement.objects.filter(Q(title__icontains=term) | Q(body__icontains=term), **filters)
        return self.paged(queryset, lambda item: AnnouncementSerializer(item).data)

    @transaction.atomic
    def save_announcement(self, request, pk=None):
        serializer = AnnouncementInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        reason = values.pop("reason")
        expected = values.pop("expected_update", None)
        if pk is None:
            item = Announcement.objects.create(**values)
            before = {}
        else:
            item = get_object_or_404(Announcement.objects.select_for_update(), pk=pk)
            if expected and item.updated_at != expected:
                raise WorkflowConflict("Another administrator changed this announcement. Refresh before continuing.")
            before = {"published": item.is_published}
            for field, value in values.items():
                setattr(item, field, value)
            item.save(update_fields=[*values, "updated_at"])
        audit(request.user, "announcement_change", "announcement", item.pk, reason, before,
              {"published": item.is_published})
        return Response(AnnouncementSerializer(item).data, status=201 if pk is None else 200)
