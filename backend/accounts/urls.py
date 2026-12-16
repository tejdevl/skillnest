from django.urls import path

from .views import AvatarImageView, AvatarUploadView, CsrfView, LoginView, LogoutView, ProfileView, RefreshView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="auth_csrf"),
    path("register/", RegisterView.as_view(), name="auth_register"),
    path("token/", LoginView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", RefreshView.as_view(), name="token_refresh"),
    path("logout/", LogoutView.as_view(), name="auth_logout"),
    path("me/", ProfileView.as_view(), name="auth_me"),
    path("me/avatar/", AvatarUploadView.as_view(), name="profile-avatar-upload"),
    path("avatars/<int:user_id>/", AvatarImageView.as_view(), name="profile-avatar-image"),
]
