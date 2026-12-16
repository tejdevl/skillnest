from django.db import transaction
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404
from django.utils.cache import add_never_cache_headers
from django.utils import timezone
from rest_framework import filters, generics, mixins, permissions, serializers, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from accounts.models import User
from companies.views import CompanyPagination
from config.private_views import PrivateResponseMixin
from jobs.workflow import IsMember, WorkflowConflict
from notifications.events import notify
from notifications.models import Notification
from skills.matching import profile_skill_ids, rank_by_skill_match, skill_match
from skills.views import RecommendationList

from .currencies import DEFAULT_PROJECT_CURRENCY, PROJECT_CURRENCIES
from .deletion import delete_project, with_deletion_history
from .models import Contract, Project, Proposal, SavedProject, WorkSubmission
from .serializers import (
    ContractSerializer, ManagedProjectSerializer, OwnerProposalSerializer, ProjectDeleteSerializer,
    ProjectDetailSerializer, ProjectFiltersSerializer, ProjectStatusSerializer, ProjectSummarySerializer,
    ProjectWriteSerializer, ProposalSerializer, ProposalStatusSerializer, ProposalWriteSerializer,
    SubmissionReviewSerializer, SubmissionWriteSerializer, WorkSubmissionSerializer,
)
from .workflow import change_project_status, restore_project, review_proposal, review_submission


def project_details(queryset):
    return queryset.select_related("owner").prefetch_related("required_skills")


def proposal_details(queryset):
    return queryset.select_related("project", "applicant", "contract")


def user_contracts(user):
    return Contract.objects.filter(Q(project__owner=user) | Q(proposal__applicant=user))


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def project_currencies(request):
    return Response({"default": DEFAULT_PROJECT_CURRENCY, "codes": PROJECT_CURRENCIES})


class ProjectDirectoryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    pagination_class = CompanyPagination
    filter_backends = [filters.SearchFilter]
    search_fields = ["title", "description", "category", "required_skills__name"]
    serializer_class = ProjectSummarySerializer

    def get_queryset(self):
        return project_details(Project.objects.public()).order_by("-opened_at", "-pk")

    def filter_queryset(self, queryset):
        if self.action != "list":
            return queryset
        query = ProjectFiltersSerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return super().filter_queryset(query.apply(queryset))

    def retrieve(self, request, *args, **kwargs):
        project = self.get_object()
        data = ProjectDetailSerializer(project).data
        if request.user.is_authenticated:
            data["is_owner"] = project.owner_id == request.user.pk
            data["is_saved"] = SavedProject.objects.filter(project=project, user=request.user).exists()
            if request.user.role == User.Role.MEMBER:
                data["proposal_id"] = project.proposals.filter(applicant=request.user).values_list("pk", flat=True).first()
                if not data["is_owner"]:
                    data["skill_match"] = skill_match(project, profile_skill_ids(request.user))
        response = Response(data)
        add_never_cache_headers(response)
        return response


class RecommendedProjects(RecommendationList):
    serializer_class = ProjectSummarySerializer

    def get_queryset(self):
        eligible = Project.objects.public().exclude(owner=self.request.user).exclude(
            proposals__applicant=self.request.user,
        )
        return rank_by_skill_match(project_details(eligible), self.member_skill_ids, "opened_at")


class ProjectStatusFilter(serializers.Serializer):
    status = serializers.ChoiceField(choices=Project.Status.choices, required=False)


class ProposalStatusFilter(serializers.Serializer):
    status = serializers.ChoiceField(choices=Proposal.Status.choices, required=False)
    proposal = serializers.IntegerField(source="pk", min_value=1, max_value=2**63 - 1, required=False)


class ContractStatusFilter(serializers.Serializer):
    status = serializers.ChoiceField(choices=Contract.Status.choices, required=False)


class PrivateWorkspace(PrivateResponseMixin):
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = CompanyPagination

    def filter_status(self, queryset, serializer_class):
        query = serializer_class(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return queryset.filter(**query.validated_data)

    def page_response(self, queryset, serializer_class=None):
        page = self.paginate_queryset(queryset)
        serializer = serializer_class or self.get_serializer_class()
        return self.get_paginated_response(serializer(page, many=True, context=self.get_serializer_context()).data)


class MyProjectViewSet(PrivateWorkspace, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ManagedProjectSerializer

    def owned_projects(self):
        return Project.objects.filter(owner=self.request.user)

    def get_queryset(self):
        projects = self.owned_projects()
        # Owners can read metadata from old proposal links after soft deletion.
        if self.action != "retrieve":
            projects = projects.not_deleted()
        details = project_details(projects).select_related("contract").with_opening_history()
        return with_deletion_history(details).annotate(proposal_count=Count("proposals")).order_by("-created_at", "-pk")

    def list(self, request):
        projects = self.filter_status(self.get_queryset(), ProjectStatusFilter)
        if request.query_params.get("status") == Project.Status.OPEN:
            projects = projects.order_by(F("opened_at").desc(nulls_last=True), "-pk")
        return self.page_response(projects)

    def project_response(self, project, status=200):
        return Response(self.get_serializer(self.get_queryset().get(pk=project.pk)).data, status=status)

    def lock_owned(self, pk):
        return get_object_or_404(self.owned_projects().not_deleted().select_for_update(), pk=pk)

    @transaction.atomic
    def create(self, request):
        serializer = ProjectWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self.project_response(serializer.save(owner=request.user), status=201)

    @transaction.atomic
    def partial_update(self, request, pk):
        project = self.lock_owned(pk)
        if project.status not in {Project.Status.DRAFT, Project.Status.OPEN}:
            raise WorkflowConflict("Only drafts and open projects can be edited.")
        serializer = ProjectWriteSerializer(project, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if (
            project.status == Project.Status.OPEN
            and project.proposal_deadline < timezone.localdate()
            and serializer.validated_data.get("proposal_deadline", project.proposal_deadline) != project.proposal_deadline
        ):
            raise WorkflowConflict("Use Extend deadline and reopen to update the deadline of an expired project.")
        return self.project_response(serializer.save())

    @transaction.atomic
    def transition(self, request, pk):
        project = self.lock_owned(pk)
        serializer = ProjectStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_project_status(project, **serializer.validated_data)
        return self.project_response(project)

    @transaction.atomic
    def restore(self, request, pk):
        project = self.lock_owned(pk)
        restore_project(project)
        return self.project_response(project)

    @transaction.atomic
    def destroy(self, request, pk):
        project = self.lock_owned(pk)
        serializer = ProjectDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delete_project(project, **serializer.validated_data)
        return Response({"mode": serializer.validated_data["mode"]})

    def proposals(self, request, pk):
        project = get_object_or_404(self.owned_projects().prefetch_related("required_skills"), pk=pk)
        queryset = project.proposals.select_related("contract", "applicant__profile").prefetch_related(
            "applicant__profile__skills",
        )
        return self.page_response(self.filter_status(queryset, ProposalStatusFilter), OwnerProposalSerializer)

    @transaction.atomic
    def review(self, request, pk, proposal_id):
        project = self.lock_owned(pk)
        proposal = get_object_or_404(project.proposals.all(), pk=proposal_id)
        proposal.project = project
        serializer = ProposalStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review_proposal(proposal, serializer.validated_data["status"])
        return Response(OwnerProposalSerializer(proposal).data)

    def counts(self, request):
        counts = self.owned_projects().not_deleted().aggregate(
            total=Count("pk"),
            open_projects=Count("pk", filter=Q(status=Project.Status.OPEN, proposal_deadline__gte=timezone.localdate())),
            **{status: Count("pk", filter=Q(status=status)) for status in Project.Status.values},
        )
        return Response({
            "projects": counts["total"],
            "open_projects": counts["open_projects"],
            "status_counts": {status: counts[status] for status in Project.Status.values},
            "proposals": Proposal.objects.filter(applicant=request.user).count(),
            "active_contracts": user_contracts(request.user).filter(status=Contract.Status.ACTIVE).count(),
            "saved_projects": SavedProject.objects.filter(user=request.user, project__in=Project.objects.public()).count(),
        })


class MyProposalViewSet(PrivateWorkspace, viewsets.GenericViewSet):
    permission_classes = [IsMember]
    serializer_class = ProposalSerializer

    def list(self, request):
        queryset = proposal_details(Proposal.objects.filter(applicant=request.user))
        return self.page_response(self.filter_status(queryset, ProposalStatusFilter))

    @transaction.atomic
    def create(self, request, pk):
        project = get_object_or_404(Project.objects.public().select_for_update(), pk=pk)
        if project.owner_id == request.user.pk:
            raise PermissionDenied("You can’t submit a proposal for your own project.")
        if project.proposals.filter(applicant=request.user).exists():
            raise WorkflowConflict("You already submitted a proposal for this project.")
        serializer = ProposalWriteSerializer(data=request.data, context={"project": project})
        serializer.is_valid(raise_exception=True)
        proposal = serializer.save(project=project, applicant=request.user)
        notify(Notification.Kind.PROPOSAL_RECEIVED, project.owner_id, "proposal", proposal.pk)
        return Response(self.get_serializer(proposal).data, status=201)


class SavedProjectViewSet(PrivateWorkspace, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = ProjectSummarySerializer

    def get_queryset(self):
        return project_details(Project.objects.public().filter(bookmarks__user=self.request.user)).order_by(
            "-bookmarks__created_at", "-bookmarks__pk"
        )

    @transaction.atomic
    def save_project(self, request, pk):
        project = get_object_or_404(Project.objects.public().select_for_update(), pk=pk)
        SavedProject.objects.get_or_create(user=request.user, project=project)
        return Response(status=204)

    def unsave_project(self, request, pk):
        SavedProject.objects.filter(user=request.user, project_id=pk).delete()
        return Response(status=204)


class ContractViewSet(PrivateWorkspace, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ContractSerializer

    def get_queryset(self):
        return user_contracts(self.request.user).select_related("project__owner", "proposal__applicant")

    def list(self, request):
        return self.page_response(self.filter_status(self.get_queryset(), ContractStatusFilter))

    def lock_contract(self, pk):
        project_ids = user_contracts(self.request.user).filter(pk=pk).values("project_id")
        project = get_object_or_404(Project.objects.select_for_update(), pk__in=project_ids)
        contract = get_object_or_404(self.get_queryset(), pk=pk, project=project)
        contract.project = project
        return contract

    def submissions(self, request, pk):
        return self.page_response(self.get_object().submissions.all(), WorkSubmissionSerializer)

    @transaction.atomic
    def submit_work(self, request, pk):
        contract = self.lock_contract(pk)
        if contract.proposal.applicant_id != request.user.pk:
            raise PermissionDenied("Only the assigned freelancer can submit work.")
        if contract.status != Contract.Status.ACTIVE or contract.submissions.filter(
            status=WorkSubmission.Status.SUBMITTED
        ).exists():
            raise WorkflowConflict("This contract cannot receive a submission right now.")
        serializer = SubmissionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = contract.submissions.create(**serializer.validated_data)
        notify(Notification.Kind.WORK_DELIVERED, contract.project.owner_id, "submission", submission.pk)
        return Response(WorkSubmissionSerializer(submission).data, status=201)

    @transaction.atomic
    def review_work(self, request, pk, submission_id):
        contract = self.lock_contract(pk)
        if contract.project.owner_id != request.user.pk:
            raise PermissionDenied("Only the project owner can review work.")
        submission = get_object_or_404(contract.submissions.all(), pk=submission_id)
        submission.contract = contract
        serializer = SubmissionReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review_submission(submission, **serializer.validated_data)
        return Response(WorkSubmissionSerializer(submission).data)
