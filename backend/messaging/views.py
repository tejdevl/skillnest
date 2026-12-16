from django.db import transaction
from django.db.models import Count, IntegerField, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework import mixins, viewsets
from rest_framework.pagination import CursorPagination
from rest_framework.response import Response

from config.private_views import InboxPagination, PrivateResponseMixin

from .models import ReadState
from .serializers import ConversationSerializer, ConversationStartSerializer, MarkReadSerializer, MessageSerializer, MessageWriteSerializer
from .workflow import conversations_for, open_conversation, send_message, unread_messages


class MessagePagination(CursorPagination):
    page_size = 30
    ordering = "-id"


class ConversationViewSet(PrivateResponseMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ConversationSerializer
    pagination_class = InboxPagination

    def get_queryset(self):
        unread = unread_messages(self.request.user).filter(conversation_id=OuterRef("pk")).order_by()
        counts = unread.values("conversation_id").annotate(total=Count("pk")).values("total")
        return conversations_for(self.request.user).select_related(
            "owner__profile", "applicant__profile", "last_message", "application__job__company",
            "proposal__project", "proposal__contract",
        ).annotate(unread_count=Coalesce(Subquery(counts, output_field=IntegerField()), Value(0)))

    @transaction.atomic
    def create(self, request):
        serializer = ConversationStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data
        conversation, created = open_conversation(request.user, fields["context_type"], fields["context_id"])
        return Response(self.get_serializer(self.get_queryset().get(pk=conversation.pk)).data, status=201 if created else 200)

    def history(self, request, pk):
        conversation = get_object_or_404(conversations_for(request.user), pk=pk)
        paginator = MessagePagination()
        page = paginator.paginate_queryset(conversation.messages.all(), request, view=self)
        return paginator.get_paginated_response(MessageSerializer(page, many=True).data)

    @transaction.atomic
    def send(self, request, pk):
        conversation = get_object_or_404(conversations_for(request.user), pk=pk)
        serializer = MessageWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = send_message(conversation, request.user, serializer.validated_data["text"])
        return Response(MessageSerializer(message).data, status=201)

    @transaction.atomic
    def mark_read(self, request, pk):
        conversation = get_object_or_404(conversations_for(request.user).select_for_update(), pk=pk)
        serializer = MarkReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = get_object_or_404(conversation.messages, pk=serializer.validated_data["message_id"])
        state, created = ReadState.objects.get_or_create(
            conversation=conversation, user=request.user, defaults={"last_read_message": message},
        )
        if not created and message.pk > state.last_read_message_id:
            state.last_read_message = message
            state.save(update_fields=["last_read_message", "updated_at"])
        return Response(status=204)

    def unread_count(self, request):
        return Response({"unread_count": unread_messages(request.user).count()})
