from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.response import Response

from config.private_views import InboxPagination, PrivateResponseMixin

from .models import Notification
from .serializers import NotificationSerializer


class NotificationViewSet(PrivateResponseMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    pagination_class = InboxPagination

    def for_recipient(self):
        return Notification.objects.filter(recipient=self.request.user)

    def get_queryset(self):
        return self.for_recipient().select_related(
            "application__job", "proposal__project", "contract__project", "submission__contract__project",
            "message__conversation__application__job", "message__conversation__proposal__project",
        ).defer("message__text")

    def unread_count(self, request):
        return Response({"unread_count": self.for_recipient().filter(read_at__isnull=True).count()})

    def mark_read(self, request, pk):
        event = self.get_object()
        self.for_recipient().filter(pk=event.pk, read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=204)

    def mark_all_read(self, request):
        self.for_recipient().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=204)
