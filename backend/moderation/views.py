from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from accounts.models import User
from companies.models import Company
from config.private_views import InboxPagination, PrivateResponseMixin
from config.serializers import TextField
from freelancing.deletion import deletion_policy
from freelancing.models import Contract, Project
from jobs.models import Job
from jobs.workflow import WorkflowConflict, can_reopen_job, job_restore_block
from messaging.models import Message
from messaging.workflow import conversations_for
from reviews.models import Review

from .models import AuditLog, Report, ReportTarget
from .serializers import (
    AccountStateInput, AuditSerializer, DecisionInput, ModerationInput, ReasonInput, ReportInput, ReportSerializer,
    StaffReportSerializer, VerificationInput,
)
from .services import (
    CONTENT_MODELS, audit, authorized, change_account_status, change_content, model_permission, require, resolve_report,
    verify_company, can_release_project, project_history,
)


def reportable_targets(user, kind):
    if kind == ReportTarget.MESSAGE:
        return Message.objects.filter(conversation__in=conversations_for(user)).exclude(sender=user)
    if kind == ReportTarget.REVIEW:
        return Review.objects.filter(is_moderated=False, recipient__is_active=True, reviewer__is_active=True)
    if kind == ReportTarget.COMPANY:
        return Company.objects.filter(Q(is_active=True, is_moderated=False) | Q(owner=user))
    if kind == ReportTarget.JOB:
        return Job.objects.filter(Q(pk__in=Job.objects.public()) | Q(company__owner=user))
    return Project.objects.not_deleted().filter(Q(pk__in=Project.objects.public()) | Q(owner=user))


class ReportsView(PrivateResponseMixin, generics.ListCreateAPIView):
    serializer_class = ReportSerializer
    pagination_class = InboxPagination
    throttle_classes = [ScopedRateThrottle]

    def get_throttles(self):
        self.throttle_scope = "report" if self.request.method == "POST" else None
        return super().get_throttles()

    def get_queryset(self):
        return Report.objects.filter(reporter=self.request.user)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = ReportInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data
        kind = fields["target_type"]
        available = reportable_targets(request.user, kind).select_for_update(of=("self",), no_key=True)
        target = get_object_or_404(available.only("pk"), pk=fields["target_id"])
        report, created = Report.objects.get_or_create(
            reporter=request.user, **{kind: target},
            defaults={"target_kind": kind, "reason": fields["reason"]},
        )
        if not created:
            raise WorkflowConflict("You already reported this record.")
        return Response(self.get_serializer(report).data, status=201)


STAT_MODELS = {"users": User, "companies": Company, "jobs": Job, "projects": Project, "contracts": Contract}


def account_row(user):
    return {
        "id": user.pk, "name": user.get_full_name(), "email": user.email, "role": user.role, "is_active": user.is_active,
        "is_staff": user.is_staff, "is_superuser": user.is_superuser,
        "retired": user.retired, "can_promote": user.is_active and user.has_usable_password() and not user.is_superuser,
        "is_protected": user.is_staff or user.is_superuser or user.has_groups or user.has_direct_permissions,
    }


def content_row(kind, item, *, owner=False):
    row = {"id": item.pk, "hidden": item.is_moderated}
    if kind == ReportTarget.COMPANY:
        row.update(title=item.name, verified=item.is_verified, status="ACTIVE" if item.is_active else "ARCHIVED")
    elif kind == ReportTarget.REVIEW:
        row.update(title=f"Review #{item.pk}", rating=item.rating, feedback=item.feedback, reviewer_id=item.reviewer_id,
                   reviewer=item.reviewer.get_full_name(), recipient_id=item.recipient_id, contract_id=item.contract_id)
    elif kind == ReportTarget.PROJECT and item.deleted_at is not None:
        row.update(title=item.title, status="DELETED")
    else:
        row.update(title=item.title, status=item.status)
    if kind == ReportTarget.PROJECT:
        row.update(deletion=deletion_policy(item), deadline=item.proposal_deadline,
                   can_release=can_release_project(item),
                   can_reopen=item.status in {"CANCELLED", "OPEN"} and not item.opening_block())
    if kind == ReportTarget.JOB:
        row.update(deadline=item.deadline, can_reopen=can_reopen_job(item),
                   can_restore=job_restore_block(item, platform_owner=True) is None,
                   dependencies={"applications": item.application_count, "bookmarks": item.bookmark_count,
                                 "reports": item.has_reports},
                   can_delete=item.status == Job.Status.ARCHIVED and not (
                       item.is_moderated or item.company.is_moderated or item.application_count
                       or item.bookmark_count or item.has_reports
                   ))
    if kind == ReportTarget.COMPANY:
        row.update(dependencies={"jobs": item.job_count, "reports": item.report_count},
                   can_delete=not (item.is_active or item.is_moderated or item.job_count or item.report_count))
    if not owner:
        row.pop("dependencies", None)
        row.pop("can_release", None)
    return row


class SearchFilter(serializers.Serializer):
    search = TextField(max_length=150, allow_blank=True, required=False)


class AccountFilter(SearchFilter):
    role = serializers.ChoiceField(choices=User.Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)
    retired = serializers.BooleanField(required=False)


class ContentFilter(SearchFilter):
    hidden = serializers.BooleanField(required=False)
    status = serializers.ChoiceField(choices={"ACTIVE", "ARCHIVED", "DELETED", *Job.Status.values, *Project.Status.values}, required=False)
    verified = serializers.BooleanField(required=False)
    rating = serializers.IntegerField(min_value=1, max_value=5, required=False)


class AuditFilter(SearchFilter):
    actor_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)
    action = TextField(max_length=36, required=False)
    start = serializers.DateField(source="created_at__date__gte", required=False)
    end = serializers.DateField(source="created_at__date__lte", required=False)
    target_kind = TextField(max_length=12, required=False)


class ReportFilter(SearchFilter):
    target_kind = serializers.ChoiceField(choices=ReportTarget.choices, required=False)
    status = serializers.ChoiceField(choices=Report.Status.choices, required=False)


class StaffWorkspace(PrivateResponseMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdminUser]
    pagination_class = InboxPagination

    def paged(self, queryset, render):
        return self.get_paginated_response([render(item) for item in self.paginate_queryset(queryset)])

    def capabilities(self, request):
        actor = request.user
        return Response({
            "stats": authorized(actor, "moderation.view_dashboard"),
            "accounts": authorized(actor, "accounts.view_user"),
            "account_status": authorized(actor, "accounts.change_user", "moderation.manage_account_status"),
            "verify_company": authorized(actor, "companies.change_company", "companies.verify_company"),
            "reports": authorized(actor, "moderation.view_report"),
            "resolve_reports": authorized(actor, "moderation.view_report", "moderation.change_report"),
            "message_evidence": authorized(actor, "moderation.view_report", "moderation.view_message_evidence"),
            "audit": authorized(actor, "moderation.view_auditlog"),
            "content": {
                kind: authorized(actor, model_permission(model, "view")) for kind, model in CONTENT_MODELS.items()
            },
            "moderate": {
                kind: authorized(actor, "moderation.moderate_content", model_permission(model, "change"))
                for kind, model in CONTENT_MODELS.items()
            },
        })

    def stats(self, request):
        require(request.user, "moderation.view_dashboard")
        subcounts = {
            "users": {"active": Q(is_active=True), "staff": Q(is_staff=True)},
            "companies": {"active": Q(is_active=True), "verified": Q(is_verified=True), "hidden": Q(is_moderated=True)},
            "jobs": {"published": Q(status=Job.Status.PUBLISHED), "hidden": Q(is_moderated=True)},
            "projects": {"open": Q(status=Project.Status.OPEN), "hidden": Q(is_moderated=True)},
            "contracts": {"active": Q(status=Contract.Status.ACTIVE), "completed": Q(status=Contract.Status.COMPLETED)},
        }
        return Response({
            name: (Project.objects.not_deleted() if model is Project else model.objects.all()).aggregate(total=Count("pk"), **{
                label: Count("pk", filter=predicate) for label, predicate in subcounts[name].items()
            })
            for name, model in STAT_MODELS.items() if authorized(request.user, model_permission(model, "view"))
        })

    def accounts(self, request):
        require(request.user, "accounts.view_user")
        query = AccountFilter(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        term = filters.pop("search", "")
        accounts = User.objects.order_by("pk").annotate(
            retired=Exists(AuditLog.retirement(OuterRef("pk"))),
            has_groups=Exists(User.groups.through.objects.filter(user_id=OuterRef("pk"))),
            has_direct_permissions=Exists(User.user_permissions.through.objects.filter(user_id=OuterRef("pk"))),
        ).filter(Q(email__icontains=term) | Q(first_name__icontains=term) | Q(last_name__icontains=term), **filters)
        return self.paged(accounts, account_row)

    def account_status(self, request, pk):
        require(request.user, "accounts.change_user", "moderation.manage_account_status")
        serializer = AccountStateInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = change_account_status(request.user, pk, **serializer.validated_data)
        return Response({"id": account.pk, "is_active": account.is_active})

    def content(self, request, kind):
        model = get_content_model(kind)
        require(request.user, model_permission(model, "view"))
        queryset = model.objects.order_by("-pk")
        query = ContentFilter(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        term = query.validated_data.get("search")
        if term:
            field = {"company": "name", "review": "feedback"}.get(kind, "title")
            queryset = queryset.filter(**{f"{field}__icontains": term})
        if "hidden" in query.validated_data:
            queryset = queryset.filter(is_moderated=query.validated_data["hidden"])
        filters = query.validated_data
        status = filters.get("status")
        if kind == ReportTarget.COMPANY:
            queryset = queryset.annotate(job_count=Count("jobs", distinct=True), report_count=Count("reports", distinct=True))
            if status:
                queryset = queryset.filter(is_active=status == "ACTIVE")
            if "verified" in filters:
                queryset = queryset.filter(is_verified=filters["verified"])
        elif kind == ReportTarget.REVIEW:
            queryset = queryset.select_related("reviewer")
            if "rating" in filters:
                queryset = queryset.filter(rating=filters["rating"])
        elif kind == ReportTarget.JOB:
            queryset = queryset.select_related("company").annotate(
                application_count=Count("applications", distinct=True), bookmark_count=Count("bookmarks", distinct=True),
                has_reports=Exists(Report.objects.filter(job_id=OuterRef("pk")))
            )
            if status:
                queryset = queryset.filter(status=status)
        else:
            queryset = project_history(queryset)
            if status == "DELETED":
                queryset = queryset.filter(deleted_at__isnull=False)
            elif status:
                queryset = queryset.not_deleted().filter(status=status)
        return self.paged(queryset, lambda item: content_row(kind, item, owner=request.user.is_superuser))

    def moderation(self, request, kind, pk):
        model = get_content_model(kind)
        require(request.user, "moderation.moderate_content", model_permission(model, "change"))
        serializer = ModerationInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = change_content(request.user, kind, pk, **serializer.validated_data)
        return Response({"id": item.pk, "hidden": item.is_moderated})

    def verification(self, request, pk):
        require(request.user, "companies.change_company", "companies.verify_company")
        serializer = VerificationInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        company = verify_company(request.user, pk, **serializer.validated_data)
        return Response({"id": company.pk, "verified": company.is_verified})

    def reports(self, request):
        require(request.user, "moderation.view_report")
        query = ReportFilter(data=request.query_params)
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        term = filters.pop("search", "")
        reports = Report.objects.filter(**filters).filter(
            Q(reason__icontains=term) | Q(resolution_reason__icontains=term) | Q(target_kind__icontains=term),
        ).select_related("company", "job", "project").defer(
            "company__description", "job__description", "job__requirements", "project__description",
        )
        return self.paged(reports, lambda item: StaffReportSerializer(item).data)

    def resolve(self, request, pk):
        require(request.user, "moderation.view_report", "moderation.change_report")
        serializer = DecisionInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = resolve_report(request.user, pk, **serializer.validated_data)
        return Response(StaffReportSerializer(report).data)

    @transaction.atomic
    def evidence(self, request, pk):
        require(request.user, "moderation.view_report", "moderation.view_message_evidence")
        serializer = ReasonInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = get_object_or_404(
            Report.objects.select_for_update(of=("self",)).select_related("message"),
            pk=pk, target_kind=ReportTarget.MESSAGE, status=Report.Status.PENDING,
        )
        audit(request.user, "message_evidence_access", "report", pk, serializer.validated_data["reason"],
              {}, {"message_id": report.message_id})
        return Response({"id": report.message_id, "text": report.message.text, "created_at": report.message.created_at})

    def audit_list(self, request):
        require(request.user, "moderation.view_auditlog")
        query = AuditFilter(data=request.query_params)
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        term = filters.pop("search", "")
        events = AuditLog.objects.filter(**filters).filter(
            Q(reason__icontains=term) | Q(action__icontains=term) | Q(target_kind__icontains=term),
        )
        if term.isascii() and term.isdecimal() and int(term) <= 2**63 - 1:
            events = AuditLog.objects.filter(**filters).filter(
                Q(pk__in=events.values("pk")) | Q(target_id=term) | Q(actor_id=term),
            )
        return self.paged(events, lambda item: AuditSerializer(item).data)


def get_content_model(kind):
    if kind not in CONTENT_MODELS:
        raise NotFound("This content type is unavailable.")
    return CONTENT_MODELS[kind]
