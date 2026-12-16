from django.urls import path

from .views import ContractReviews, PublicReviews


urlpatterns = [
    path("users/<int:pk>/", PublicReviews.as_view(), name="public-user-reviews"),
    path("contracts/<int:pk>/", ContractReviews.as_view(), name="contract-reviews"),
]
