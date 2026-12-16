from django.urls import path

from .views import (
    ContractViewSet, MyProjectViewSet, MyProposalViewSet, ProjectDirectoryViewSet, RecommendedProjects, SavedProjectViewSet,
    project_currencies,
)


urlpatterns = [
    path("", ProjectDirectoryViewSet.as_view({"get": "list"}), name="project-list"),
    path("currencies/", project_currencies, name="project-currencies"),
    path("recommended/", RecommendedProjects.as_view(), name="recommended-projects"),
    path("mine/", MyProjectViewSet.as_view({"get": "list", "post": "create"}), name="my-projects"),
    path("mine/counts/", MyProjectViewSet.as_view({"get": "counts"}), name="project-counts"),
    path("mine/<int:pk>/", MyProjectViewSet.as_view({"get": "retrieve", "patch": "partial_update"}), name="my-project"),
    path("mine/<int:pk>/status/", MyProjectViewSet.as_view({"post": "transition"}), name="my-project-status"),
    path("mine/<int:pk>/delete/", MyProjectViewSet.as_view({"delete": "destroy"}), name="delete-project"),
    path("mine/<int:pk>/restore/", MyProjectViewSet.as_view({"post": "restore"}), name="restore-project"),
    path("mine/<int:pk>/proposals/", MyProjectViewSet.as_view({"get": "proposals"}), name="project-proposals"),
    path("mine/<int:pk>/proposals/<int:proposal_id>/status/", MyProjectViewSet.as_view({"post": "review"}), name="proposal-status"),
    path("proposals/mine/", MyProposalViewSet.as_view({"get": "list"}), name="my-proposals"),
    path("saved/", SavedProjectViewSet.as_view({"get": "list"}), name="saved-projects"),
    path("saved/<int:pk>/", SavedProjectViewSet.as_view({"put": "save_project", "delete": "unsave_project"}), name="saved-project"),
    path("contracts/", ContractViewSet.as_view({"get": "list"}), name="project-contracts"),
    path("contracts/<int:pk>/", ContractViewSet.as_view({"get": "retrieve"}), name="project-contract"),
    path(
        "contracts/<int:pk>/submissions/",
        ContractViewSet.as_view({"get": "submissions", "post": "submit_work"}), name="contract-submissions",
    ),
    path(
        "contracts/<int:pk>/submissions/<int:submission_id>/review/",
        ContractViewSet.as_view({"post": "review_work"}), name="submission-review",
    ),
    path("<int:pk>/", ProjectDirectoryViewSet.as_view({"get": "retrieve"}), name="project-detail"),
    path("<int:pk>/proposals/", MyProposalViewSet.as_view({"post": "create"}), name="submit-proposal"),
]
