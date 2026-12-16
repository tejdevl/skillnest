from collections.abc import Mapping

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.middleware.csrf import get_token, rotate_token
from django.shortcuts import get_object_or_404
from django.utils.cache import add_never_cache_headers
from rest_framework import generics
from rest_framework.authentication import SessionAuthentication
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView, TokenViewBase

from messaging.workflow import conversations_for

from .avatars import avatar_version, replace_avatar
from .models import User, UserProfile
from .serializers import (
    AvatarUploadSerializer,
    LoginSerializer,
    ProfileSerializer,
    RegistrationSerializer,
    RotatingRefreshSerializer,
    lock_refresh_token,
)

REFRESH_COOKIE = "skillnest_refresh"
COOKIE_PATH = "/api/auth/"


def uses_cookie_auth(request):
    # Original API clients can use a JSON token pair; browser requests always use cookies.
    return (
        REFRESH_COOKIE in request.COOKIES
        or "Origin" in request.headers
        or "Sec-Fetch-Site" in request.headers
        or "X-CSRFToken" in request.headers
    )


def set_refresh_cookie(response, refresh):
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=int(api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
        secure=settings.AUTH_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
        path=COOKIE_PATH,
    )


class NoStoreMixin:
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        add_never_cache_headers(response)
        return response


class CookieTokenMixin(NoStoreMixin):
    def get_serializer_context(self):
        return {**super().get_serializer_context(), "cookie_auth": uses_cookie_auth(self.request)}


class CsrfView(NoStoreMixin, APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class RegisterView(NoStoreMixin, generics.CreateAPIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    serializer_class = RegistrationSerializer
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "registration"


class LoginView(CookieTokenMixin, TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        cookie_auth = uses_cookie_auth(request)
        if cookie_auth:
            SessionAuthentication().enforce_csrf(request)
        response = super().post(request, *args, **kwargs)
        if cookie_auth:
            rotate_token(request)
            set_refresh_cookie(response, response.data.pop("refresh"))
        return response


class RefreshView(CookieTokenMixin, TokenRefreshView):
    serializer_class = RotatingRefreshSerializer
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "refresh"

    def post(self, request, *args, **kwargs):
        cookie_auth = uses_cookie_auth(request)
        if cookie_auth:
            SessionAuthentication().enforce_csrf(request)
            refresh = request.COOKIES.get(REFRESH_COOKIE)
            if not refresh:
                raise InvalidToken("No refresh session is available.")
            data = {"refresh": refresh}
        else:
            data = request.data
        serializer = self.get_serializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, User.DoesNotExist) as exc:
            raise InvalidToken("The refresh token is invalid or expired.") from exc
        response = Response(serializer.validated_data)
        if cookie_auth:
            set_refresh_cookie(response, response.data.pop("refresh"))
        return response


class LogoutView(NoStoreMixin, TokenViewBase):
    def post(self, request):
        cookie_auth = uses_cookie_auth(request)
        if cookie_auth:
            SessionAuthentication().enforce_csrf(request)
            value = request.COOKIES.get(REFRESH_COOKIE)
        else:
            data = request.data
            value = data.get("refresh") if isinstance(data, Mapping) else None
        try:
            with transaction.atomic():
                lock_refresh_token(value).blacklist()
        except TokenError:
            # An absent, expired or already revoked token also leaves no refresh session.
            pass
        response = Response(status=204)
        if cookie_auth:
            response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH, samesite="Lax")
        return response


class ProfileView(NoStoreMixin, generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    http_method_names = ("get", "patch", "head", "options")

    def get_object(self):
        return self.request.user


class AvatarUploadView(NoStoreMixin, APIView):
    parser_classes = (MultiPartParser,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "avatar"

    def put(self, request):
        serializer = AvatarUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = replace_avatar(request.user, serializer.validated_data["image"])
        return Response({"avatar_version": avatar_version(user.profile)})

    def delete(self, request):
        replace_avatar(request.user, None)
        return Response({"avatar_version": ""})


class AvatarImageView(NoStoreMixin, APIView):
    def get(self, request, user_id):
        if user_id != request.user.pk and not conversations_for(request.user).filter(
            Q(owner_id=user_id) | Q(applicant_id=user_id),
        ).exists():
            raise Http404
        profile = get_object_or_404(UserProfile, user_id=user_id, user__is_active=True)
        version = avatar_version(profile)
        if not version or request.query_params.get("v", version) != version:
            raise Http404
        try:
            image = profile.avatar.open("rb")
        except FileNotFoundError as error:
            raise Http404 from error
        response = FileResponse(image, content_type="image/jpeg")
        response["X-Content-Type-Options"] = "nosniff"
        return response
