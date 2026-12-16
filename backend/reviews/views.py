from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.models import User
from config.private_views import InboxPagination, PrivateResponseMixin
from freelancing.models import Contract
from freelancing.views import user_contracts
from jobs.workflow import WorkflowConflict

from .models import Review
from .serializers import ContractReviewSerializer, PublicReviewSerializer, ReviewIdentitySerializer, ReviewWriteSerializer


class PublicReviews(PrivateResponseMixin, generics.GenericAPIView):
    permission_classes = [AllowAny]
    pagination_class = InboxPagination

    def get(self, request, pk):
        recipient = get_object_or_404(User.objects.filter(is_active=True).only("first_name", "last_name"), pk=pk)
        reviews = Review.objects.filter(recipient=recipient, reviewer__is_active=True, is_moderated=False)
        stats = reviews.aggregate(average=Avg("rating"), count=Count("pk"))
        if not stats["count"] and not self.can_see_empty_summary(request.user, recipient):
            raise Http404
        page = self.paginate_queryset(reviews.select_related("reviewer").only(
            "id", "rating", "feedback", "created_at", "reviewer__first_name", "reviewer__last_name",
        ))
        response = self.get_paginated_response(PublicReviewSerializer(page, many=True).data)
        response.data["recipient"] = ReviewIdentitySerializer(recipient).data
        response.data["average_rating"] = round(stats["average"], 2) if stats["count"] else None
        return response

    def can_see_empty_summary(self, requester, recipient):
        if not requester.is_authenticated:
            return False
        return requester.pk == recipient.pk or user_contracts(requester).filter(
            Q(project__owner=recipient) | Q(proposal__applicant=recipient),
        ).exists()


class ContractReviews(PrivateResponseMixin, generics.GenericAPIView):
    def contract(self, request, pk, *, lock=False):
        contracts = user_contracts(request.user).select_related("project__owner", "proposal__applicant")
        if lock:
            contracts = contracts.select_for_update(of=("self",), no_key=True)
        return get_object_or_404(contracts, pk=pk)

    def get(self, request, pk):
        contract = self.contract(request, pk)
        reviews = list(contract.reviews.select_related("reviewer", "recipient"))
        recipient = self.counterparty(contract, request.user)
        return Response({
            "results": ContractReviewSerializer(reviews, many=True).data,
            "can_review": contract.status == Contract.Status.COMPLETED and recipient.pk != request.user.pk and not any(
                item.reviewer_id == request.user.pk for item in reviews
            ),
        })

    @transaction.atomic
    def post(self, request, pk):
        contract = self.contract(request, pk, lock=True)
        if contract.status != Contract.Status.COMPLETED:
            raise WorkflowConflict("Reviews open when the contract is completed.")
        recipient = self.counterparty(contract, request.user)
        if recipient.pk == request.user.pk:
            raise WorkflowConflict("A review must be about the other participant.")
        serializer = ReviewWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review, created = Review.objects.get_or_create(
            contract=contract, reviewer=request.user, defaults={"recipient": recipient, **serializer.validated_data},
        )
        if not created:
            raise WorkflowConflict("You already reviewed this contract.")
        return Response(ContractReviewSerializer(review).data, status=201)

    def counterparty(self, contract, user):
        if contract.project.owner_id == user.pk:
            return contract.proposal.applicant
        return contract.project.owner
