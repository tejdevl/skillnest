from django.urls import path

from .views import NotificationViewSet


urlpatterns = [
    path("", NotificationViewSet.as_view({"get": "list"})),
    path("unread-count/", NotificationViewSet.as_view({"get": "unread_count"})),
    path("read-all/", NotificationViewSet.as_view({"post": "mark_all_read"})),
    path("<int:pk>/read/", NotificationViewSet.as_view({"post": "mark_read"})),
]
