from django.urls import path

from .views import MemberApplicationViewSet, RecruiterApplicationViewSet, ResumeDownload


urlpatterns = [
    path("", MemberApplicationViewSet.as_view({"post": "create"}), name="application-create"),
    path("mine/", MemberApplicationViewSet.as_view({"get": "list"}), name="my-application-list"),
    path("mine/counts/", MemberApplicationViewSet.as_view({"get": "counts"}), name="my-application-counts"),
    path("<int:pk>/withdraw/", MemberApplicationViewSet.as_view({"post": "withdraw"}), name="application-withdraw"),
    path("<int:pk>/resume/", ResumeDownload.as_view(), name="application-resume"),
    path("recruiter/<int:job_pk>/", RecruiterApplicationViewSet.as_view({"get": "list"}), name="job-applicants"),
    path(
        "recruiter/<int:job_pk>/<int:pk>/status/",
        RecruiterApplicationViewSet.as_view({"post": "review"}), name="application-review",
    ),
]
