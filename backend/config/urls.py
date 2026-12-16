from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import DatabaseError
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django.utils.cache import add_never_cache_headers

from accounts.models import User
from skills.views import SkillCatalogView


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def readiness(request):
    try:
        User.objects.exists()
    except DatabaseError:
        response = Response({"status": "unavailable"}, status=503)
    else:
        response = Response({"status": "ready"})
    add_never_cache_headers(response)
    return response


urlpatterns = [
    path("django-admin/", admin.site.urls),
    re_path(r"^admin/(?P<tail>.*)$", RedirectView.as_view(url="/django-admin/%(tail)s", query_string=True)),
    path("api/health/", health, name="health"),
    path("api/ready/", readiness, name="readiness"),
    path("api/auth/", include("accounts.urls")),
    path("api/skills/", SkillCatalogView.as_view(), name="skill-catalog"),
    path("api/companies/", include("companies.urls")),
    path("api/jobs/", include("jobs.urls")),
    path("api/applications/", include("applications.urls")),
    path("api/projects/", include("freelancing.urls")),
    path("api/messages/", include("messaging.urls")),
    path("api/notifications/", include("notifications.urls")),
    path("api/reviews/", include("reviews.urls")),
    path("api/", include("moderation.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
