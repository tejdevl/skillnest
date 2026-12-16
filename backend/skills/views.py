from functools import cached_property

from rest_framework import generics
from rest_framework.response import Response

from accounts.views import NoStoreMixin
from companies.views import CompanyPagination
from jobs.workflow import IsMember

from .matching import profile_skill_ids, skill_match
from .models import Skill
from .serializers import SkillCreateSerializer, SkillSearchSerializer, SkillSerializer


class SkillCatalogView(NoStoreMixin, generics.ListCreateAPIView):
    permission_classes = [IsMember]
    pagination_class = CompanyPagination
    serializer_class = SkillSerializer

    def get_queryset(self):
        query = SkillSearchSerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return Skill.objects.filter(key__contains=query.validated_data.get("search", "").casefold())

    def create(self, request, *args, **kwargs):
        serializer = SkillCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        skill, created = Skill.objects.get_or_create(key=name.casefold(), defaults={"name": name})
        return Response(self.get_serializer(skill).data, status=201 if created else 200)


class RecommendationList(NoStoreMixin, generics.ListAPIView):
    permission_classes = [IsMember]
    pagination_class = CompanyPagination

    @cached_property
    def member_skill_ids(self):
        return profile_skill_ids(self.request.user)

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        results = self.get_serializer(page, many=True).data
        for listing, result in zip(page, results):
            result["skill_match"] = skill_match(listing, self.member_skill_ids)
        return self.get_paginated_response(results)
