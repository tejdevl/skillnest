from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils.cache import add_never_cache_headers
from rest_framework import filters, mixins, permissions, serializers, viewsets
from rest_framework.response import Response

from accounts.models import User
from applications.models import Application
from companies.models import Company
from companies.views import CompanyPagination, IsRecruiter
from skills.matching import profile_skill_ids, rank_by_skill_match, skill_match
from skills.views import RecommendationList

from .models import Job, SavedJob
from .serializers import (
    JobDetailSerializer, JobFiltersSerializer, JobStatusSerializer, JobSummarySerializer,
    JobWriteSerializer, ManagedJobSerializer,
)
from .workflow import IsMember, WorkflowConflict, change_job_status, lock_job, restore_job, staff_job_archives


def job_details(queryset):
    return queryset.select_related("company").prefetch_related("required_skills")


class JobDirectoryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    pagination_class = CompanyPagination
    filter_backends = [filters.SearchFilter]
    search_fields = ["title", "description", "requirements", "company__name", "required_skills__name"]
    serializer_class = JobSummarySerializer

    def get_queryset(self):
        return job_details(Job.objects.public()).order_by("-published_at", "-pk")

    def filter_queryset(self, queryset):
        if self.action != "list":
            return queryset
        query = JobFiltersSerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return super().filter_queryset(query.apply(queryset))

    def retrieve(self, request, *args, **kwargs):
        job = self.get_object()
        data = JobDetailSerializer(job, context=self.get_serializer_context()).data
        if request.user.is_authenticated and request.user.role == User.Role.MEMBER:
            data["is_saved"] = SavedJob.objects.filter(job=job, member=request.user).exists()
            data["application_id"] = Application.objects.filter(job=job, applicant=request.user).values_list(
                "pk", flat=True
            ).first()
            if job.company.owner_id != request.user.pk:
                data["skill_match"] = skill_match(job, profile_skill_ids(request.user))
        response = Response(data)
        add_never_cache_headers(response)
        return response


class RecommendedJobs(RecommendationList):
    serializer_class = JobSummarySerializer

    def get_queryset(self):
        eligible = Job.objects.public().exclude(company__owner=self.request.user).exclude(
            applications__applicant=self.request.user,
        )
        return rank_by_skill_match(job_details(eligible), self.member_skill_ids, "published_at")


class MyJobViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsRecruiter]
    serializer_class = ManagedJobSerializer
    pagination_class = CompanyPagination

    def owned_jobs(self):
        return Job.objects.owned_by(self.request.user)

    def get_queryset(self):
        return job_details(self.owned_jobs()).annotate(
            application_count=Count("applications"), staff_archived=Exists(staff_job_archives(OuterRef("pk"))),
        ).order_by("-created_at", "-pk")

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        job_status = request.query_params.get("status")
        if job_status:
            field = serializers.ChoiceField(choices=Job.Status.choices)
            try:
                field.run_validation(job_status)
            except serializers.ValidationError as error:
                raise serializers.ValidationError({"status": error.detail}) from error
            queryset = queryset.filter(status=job_status)
        company = request.query_params.get("company")
        if company:
            queryset = queryset.filter(company__slug=company)
        return self.get_paginated_response(self.get_serializer(self.paginate_queryset(queryset), many=True).data)

    def job_response(self, job, status=200):
        managed = self.get_queryset().get(pk=job.pk)
        return Response(self.get_serializer(managed).data, status=status)

    @transaction.atomic
    def create(self, request):
        serializer = JobWriteSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        company = get_object_or_404(
            Company.objects.select_for_update(), pk=serializer.validated_data["company"].pk,
            owner=request.user, is_active=True,
        )
        return self.job_response(serializer.save(company=company), status=201)

    @transaction.atomic
    def partial_update(self, request, pk):
        job = lock_job(self.owned_jobs(), pk)
        if not job.company.is_active or job.status == Job.Status.ARCHIVED:
            raise WorkflowConflict("Archived jobs and jobs at archived companies are read-only.")
        serializer = JobWriteSerializer(job, data=request.data, partial=True, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        return self.job_response(serializer.save())

    @transaction.atomic
    def transition(self, request, pk):
        job = lock_job(self.owned_jobs(), pk)
        serializer = JobStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_job_status(job, serializer.validated_data["status"])
        return self.job_response(job)

    @transaction.atomic
    def restore(self, request, pk):
        job = lock_job(self.owned_jobs(), pk)
        restore_job(job)
        return self.job_response(job)

    def counts(self, request):
        jobs = self.owned_jobs()
        if company := request.query_params.get("company"):
            jobs = jobs.filter(company__slug=company)
        counts = jobs.aggregate(
            total=Count("pk"),
            **{value.lower(): Count("pk", filter=Q(status=value)) for value in Job.Status.values},
        )
        counts["open"] = jobs.public().count()
        counts["applications"] = Application.objects.filter(job__in=jobs).count()
        counts["new_applications"] = Application.objects.filter(job__in=jobs, status=Application.Status.APPLIED).count()
        return Response(counts)


class SavedJobViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsMember]
    serializer_class = JobSummarySerializer
    pagination_class = CompanyPagination

    def get_queryset(self):
        return job_details(Job.objects.public().filter(bookmarks__member=self.request.user)).order_by(
            "-bookmarks__created_at", "-bookmarks__pk"
        )

    @transaction.atomic
    def save_job(self, request, pk):
        job = lock_job(Job.objects.public(), pk)
        SavedJob.objects.get_or_create(member=request.user, job=job)
        return Response(status=204)

    def unsave_job(self, request, pk):
        SavedJob.objects.filter(member=request.user, job_id=pk).delete()
        return Response(status=204)
