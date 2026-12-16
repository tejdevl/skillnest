from django.urls import path

from .views import ConversationViewSet


urlpatterns = [
    path("unread-count/", ConversationViewSet.as_view({"get": "unread_count"})),
    path("conversations/", ConversationViewSet.as_view({"get": "list", "post": "create"})),
    path("conversations/<int:pk>/", ConversationViewSet.as_view({"get": "retrieve"})),
    path("conversations/<int:pk>/messages/", ConversationViewSet.as_view({"get": "history", "post": "send"})),
    path("conversations/<int:pk>/read/", ConversationViewSet.as_view({"post": "mark_read"})),
]
