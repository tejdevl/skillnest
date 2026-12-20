from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from rest_framework import filters, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from accounts.models import User

from .images import remove_unreferenced_company_images
from .models import Company
from .serializers import CompanySerializer


class IsRecruiter(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.RECRUITER


class IsCompanyOwner(permissions.BasePermission):
    def has_object_permission(self, request, view, company):
        return company.owner_id == request.user.pk


class CompanyPagination(PageNumberPagination):
    page_size = 9
    last_page_strings = ()


class CompanyStateConflict(APIException):
    status_code = 409
    default_code = "company_state_conflict"


def has_dependent_records(company):
    database = company._state.db
    for relation in company._meta.get_fields(include_hidden=True):
        if relation.auto_created and not relation.concrete and (relation.one_to_many or relation.one_to_one):
            related = relation.related_model._base_manager.using(database)
            if related.filter(**{relation.field.name: company}).exists():
                return True
    return any(
        field.bulk_related_objects([company], database).exists()
        for field in company._meta.private_fields if hasattr(field, "bulk_related_objects")
    )


class CompanyViewSet(viewsets.ModelViewSet):
    serializer_class = CompanySerializer
    pagination_class = CompanyPagination
    lookup_field = "slug"
    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "description", "industry", "location"]

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [permissions.AllowAny()]
        return [IsRecruiter(), IsCompanyOwner()]

    def get_queryset(self):
        if self.action in {"mine", "owned_detail", "restore", "permanent_delete"}:
            queryset = Company.objects.filter(owner=self.request.user)
        elif self.action in {"list", "retrieve"}:
            queryset = Company.objects.filter(is_active=True, is_moderated=False)
        else:
            queryset = Company.objects.filter(is_active=True)
        if self.action in {"restore", "permanent_delete", "destroy", "update", "partial_update"}:
            queryset = queryset.select_for_update()
        return queryset

    def filter_queryset(self, queryset):
        if self.action != "list":
            return queryset
        queryset = super().filter_queryset(queryset)
        for field in ("industry", "location"):
            value = self.request.query_params.get(field, "").strip()
            if value:
                queryset = queryset.filter(**{f"{field}__icontains": value})
        return queryset

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])

    @action(detail=False)
    def mine(self, request):
        queryset = self.get_queryset()
        status = request.query_params.get("status", "all")
        if status not in {"all", "active", "archived"}:
            raise ValidationError({"status": "Use all, active, or archived."})

        counts = queryset.aggregate(
            total=Count("pk"),
            active=Count("pk", filter=Q(is_active=True)),
            archived=Count("pk", filter=Q(is_active=False)),
        )
        if status != "all":
            queryset = queryset.filter(is_active=status == "active")

        queryset = queryset.annotate(
            job_count=Count("jobs", distinct=True), report_count=Count("reports", distinct=True),
        ).order_by(*Company._meta.ordering)
        page = self.paginate_queryset(queryset)
        response = self.get_paginated_response(self.get_serializer(page, many=True).data)
        response.data["counts"] = counts
        return response

    @action(detail=False, url_path=r"mine/(?P<slug>[-\w]+)")
    def owned_detail(self, request, slug):
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=False, methods=["post"], url_path=r"mine/(?P<slug>[-\w]+)/restore")
    @transaction.atomic
    def restore(self, request, slug):
        company = self.get_object()
        if company.is_active:
            raise CompanyStateConflict("This company is already active.")
        company.is_active = True
        company.save(update_fields=["is_active", "updated_at"])
        return Response(self.get_serializer(company).data)

    @action(detail=False, methods=["delete"], url_path=r"mine/(?P<slug>[-\w]+)/permanent-delete")
    def permanent_delete(self, request, slug):
        try:
            with transaction.atomic():
                company = self.get_object()
                if company.is_active:
                    raise CompanyStateConflict("Archive this company before deleting it permanently.")
                if company.is_moderated:
                    raise CompanyStateConflict("Resolve the moderation hold before permanent deletion.")
                if has_dependent_records(company):
                    raise CompanyStateConflict("This company has related records and must remain archived.")
                storage = company.logo.storage
                company.delete()
                transaction.on_commit(lambda: remove_unreferenced_company_images(Company.objects, storage, slug), robust=True)
        except IntegrityError as error:
            raise CompanyStateConflict("This company has related records and must remain archived.") from error
        return Response(status=204)
