import logging
from base64 import b64encode

from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.cache import add_never_cache_headers
from rest_framework import generics, serializers, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from accounts.models import User
from companies.views import CompanyPagination, IsRecruiter
from jobs.models import Job, SavedJob
from jobs.workflow import IsMember, WorkflowConflict, lock_job
from notifications.events import notify
from notifications.models import Notification

from .models import Application
from .serializers import ApplicantSerializer, ApplicationSerializer, ApplySerializer, ReviewSerializer


logger = logging.getLogger(__name__)


def application_filter(request, queryset):
    query = ApplicationFilters(data=request.query_params)
    query.is_valid(raise_exception=True)
    return queryset.filter(**query.validated_data)


class ApplicationFilters(serializers.Serializer):
    status = serializers.ChoiceField(choices=Application.Status.choices, required=False)
    application = serializers.IntegerField(source="pk", min_value=1, max_value=2**63 - 1, required=False)


class MemberApplicationViewSet(viewsets.GenericViewSet):
    permission_classes = [IsMember]
    serializer_class = ApplicationSerializer
    pagination_class = CompanyPagination

    def get_queryset(self):
        return Application.objects.filter(applicant=self.request.user)

    def list(self, request):
        queryset = application_filter(request, self.get_queryset().select_related("job__company"))
        response = self.get_paginated_response(self.get_serializer(self.paginate_queryset(queryset), many=True).data)
        add_never_cache_headers(response)
        return response

    def counts(self, request):
        counts = self.get_queryset().aggregate(
            total=Count("pk"),
            **{value.lower(): Count("pk", filter=Q(status=value)) for value in Application.Status.values},
        )
        counts["saved"] = SavedJob.objects.filter(member=request.user, job__in=Job.objects.public()).count()
        return Response(counts)

    def create(self, request):
        serializer = ApplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data
        stored_resume = None
        try:
            with transaction.atomic():
                try:
                    job = lock_job(Job.objects.public(), fields["job"])
                except Http404 as error:
                    raise NotFound("This job is no longer accepting applications.") from error
                if self.get_queryset().filter(job=job).exists():
                    raise WorkflowConflict("You already applied to this job.")
                application = Application(
                    job=job, applicant=request.user, cover_letter=fields["cover_letter"],
                )
                application.resume.save(fields["resume"].name, fields["resume"], save=False)
                stored_resume = application.resume
                application.save(force_insert=True)
                notify(Notification.Kind.APPLICATION_RECEIVED, job.company.owner_id, "application", application.pk)
        except Exception:
            if stored_resume:
                try:
                    stored_resume.delete(save=False)
                except OSError:
                    logger.warning("Failed to remove the resume after a rolled-back application.", exc_info=True)
            raise
        response = Response(self.get_serializer(application).data, status=201)
        add_never_cache_headers(response)
        return response

    @transaction.atomic
    def withdraw(self, request, pk):
        application = get_object_or_404(self.get_queryset().select_for_update(of=("self",)).select_related("job__company"), pk=pk)
        if not application.can_withdraw():
            raise WorkflowConflict("This application can no longer be withdrawn.")
        application.set_status(Application.Status.WITHDRAWN)
        notify(
            Notification.Kind.APPLICATION_STATUS, application.job.company.owner_id,
            "application", application.pk, application.status,
        )
        response = Response(self.get_serializer(application).data)
        add_never_cache_headers(response)
        return response


class RecruiterApplicationViewSet(viewsets.GenericViewSet):
    permission_classes = [IsRecruiter]
    serializer_class = ApplicantSerializer
    pagination_class = CompanyPagination

    def list(self, request, job_pk):
        job = get_object_or_404(
            Job.objects.owned_by(request.user).select_related("company").prefetch_related("required_skills"), pk=job_pk,
        )
        candidates = job.applications.select_related("applicant__profile").prefetch_related("applicant__profile__skills")
        queryset = application_filter(request, candidates)
        page = self.paginate_queryset(queryset)
        for application in page:
            application.job = job
        response = self.get_paginated_response(self.get_serializer(page, many=True).data)
        add_never_cache_headers(response)
        return response

    @transaction.atomic
    def review(self, request, job_pk, pk):
        job = lock_job(Job.objects.owned_by(request.user), job_pk)
        application = get_object_or_404(job.applications.select_for_update(), pk=pk)
        application.job = job
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        status = serializer.validated_data["status"]
        if status not in application.review_options():
            raise WorkflowConflict("This application cannot move to the requested status.")
        application.set_status(status)
        notify(Notification.Kind.APPLICATION_STATUS, application.applicant_id, "application", application.pk, status)
        response = Response(self.get_serializer(application).data)
        add_never_cache_headers(response)
        return response


class ResumeDownload(generics.GenericAPIView):
    def get(self, request, pk):
        queryset = Application.objects.all()
        if request.user.role == User.Role.MEMBER:
            queryset = queryset.filter(applicant=request.user)
        elif request.user.role == User.Role.RECRUITER:
            queryset = queryset.filter(job__company__owner=request.user)
        else:
            queryset = queryset.none()
        application = get_object_or_404(queryset, pk=pk)
        try:
            resume = application.resume.open("rb")
        except FileNotFoundError as error:
            raise NotFound("This resume is unavailable.") from error
        if request.query_params.get("preview") == "1":
            with resume:
                response = Response({"pdf": b64encode(resume.read()).decode("ascii")})
        else:
            response = FileResponse(resume, as_attachment=True, filename="resume.pdf", content_type="application/pdf")
        add_never_cache_headers(response)
        response["X-Content-Type-Options"] = "nosniff"
        return response
