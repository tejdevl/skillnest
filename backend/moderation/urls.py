from django.urls import path

from .views import ReportsView, StaffWorkspace
from .platform import PlatformWorkspace, PublicAnnouncements


urlpatterns = [
    path("announcements/", PublicAnnouncements.as_view()),
    path("admin/platform/stats/", PlatformWorkspace.as_view({"get": "stats"})),
    path("admin/platform/accounts/<int:pk>/profile/", PlatformWorkspace.as_view({"get": "account_profile"})),
    path("admin/platform/accounts/<int:pk>/manage/", PlatformWorkspace.as_view({"post": "account_manage"})),
    path("admin/platform/content/<str:kind>/<int:pk>/delete/", PlatformWorkspace.as_view({"post": "listing_delete"})),
    path("admin/platform/accounts/", PlatformWorkspace.as_view({"get": "accounts"})),
    path("admin/platform/accounts/<int:pk>/status/", PlatformWorkspace.as_view({"patch": "account_status"})),
    path("admin/platform/content/<str:kind>/", PlatformWorkspace.as_view({"get": "content"})),
    path("admin/platform/content/<str:kind>/<int:pk>/visibility/", PlatformWorkspace.as_view({"patch": "moderation"})),
    path("admin/platform/content/<str:kind>/<int:pk>/lifecycle/", PlatformWorkspace.as_view({"post": "lifecycle"})),
    path("admin/platform/companies/<int:pk>/verification/", PlatformWorkspace.as_view({"patch": "verification"})),
    path("admin/platform/projects/<int:pk>/delete/", PlatformWorkspace.as_view({"post": "project_delete"})),
    path("admin/platform/history/<str:kind>/", PlatformWorkspace.as_view({"get": "history"})),
    path("admin/platform/reports/", PlatformWorkspace.as_view({"get": "reports"})),
    path("admin/platform/reports/<int:pk>/resolve/", PlatformWorkspace.as_view({"post": "resolve"})),
    path("admin/platform/reports/<int:pk>/evidence/", PlatformWorkspace.as_view({"post": "evidence"})),
    path("admin/platform/audit/", PlatformWorkspace.as_view({"get": "audit_list"})),
    path("admin/platform/announcements/", PlatformWorkspace.as_view({"get": "announcements", "post": "save_announcement"})),
    path("admin/platform/announcements/<int:pk>/", PlatformWorkspace.as_view({"patch": "save_announcement"})),
    path("reports/", ReportsView.as_view(), name="my-reports"),
    path("admin/capabilities/", StaffWorkspace.as_view({"get": "capabilities"})),
    path("admin/stats/", StaffWorkspace.as_view({"get": "stats"})),
    path("admin/accounts/", StaffWorkspace.as_view({"get": "accounts"})),
    path("admin/accounts/<int:pk>/status/", StaffWorkspace.as_view({"patch": "account_status"})),
    path("admin/content/<str:kind>/", StaffWorkspace.as_view({"get": "content"})),
    path("admin/content/<str:kind>/<int:pk>/visibility/", StaffWorkspace.as_view({"patch": "moderation"})),
    path("admin/companies/<int:pk>/verification/", StaffWorkspace.as_view({"patch": "verification"})),
    path("admin/reports/", StaffWorkspace.as_view({"get": "reports"})),
    path("admin/reports/<int:pk>/resolve/", StaffWorkspace.as_view({"post": "resolve"})),
    path("admin/reports/<int:pk>/evidence/", StaffWorkspace.as_view({"post": "evidence"})),
    path("admin/audit/", StaffWorkspace.as_view({"get": "audit_list"})),
]
