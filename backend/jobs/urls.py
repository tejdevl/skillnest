from django.urls import path

from .views import JobDirectoryViewSet, MyJobViewSet, RecommendedJobs, SavedJobViewSet


urlpatterns = [
    path("", JobDirectoryViewSet.as_view({"get": "list"}), name="job-list"),
    path("recommended/", RecommendedJobs.as_view(), name="recommended-jobs"),
    path("saved/", SavedJobViewSet.as_view({"get": "list"}), name="saved-job-list"),
    path("saved/<int:pk>/", SavedJobViewSet.as_view({"put": "save_job", "delete": "unsave_job"}), name="saved-job-detail"),
    path("mine/", MyJobViewSet.as_view({"get": "list", "post": "create"}), name="my-job-list"),
    path("mine/counts/", MyJobViewSet.as_view({"get": "counts"}), name="my-job-counts"),
    path("mine/<int:pk>/", MyJobViewSet.as_view({"get": "retrieve", "patch": "partial_update"}), name="my-job-detail"),
    path("mine/<int:pk>/status/", MyJobViewSet.as_view({"post": "transition"}), name="my-job-status"),
    path("mine/<int:pk>/restore/", MyJobViewSet.as_view({"post": "restore"}), name="my-job-restore"),
    path("<int:pk>/", JobDirectoryViewSet.as_view({"get": "retrieve"}), name="job-detail"),
]
