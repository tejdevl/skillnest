from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User, UserProfile


def lock_refresh_token(value):
    if not isinstance(value, str) or not value:
        raise TokenError("No refresh token was provided.")
    token = RefreshToken(value)
    # Phase 1 refresh tokens may predate the outstanding-token table.
    token.outstand()
    OutstandingToken.objects.select_for_update().get(jti=token[api_settings.JTI_CLAIM])
    token.check_blacklist()
    return token


class LoginSerializer(TokenObtainPairSerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].trim_whitespace = False

    def validate(self, attrs):
        data = super().validate(attrs)
        if self.context.get("cookie_auth"):
            data["user"] = ProfileSerializer(self.user).data
        return data


class RotatingRefreshSerializer(TokenRefreshSerializer):
    @transaction.atomic
    def validate(self, attrs):
        token = lock_refresh_token(attrs["refresh"])
        data = super().validate(attrs)
        if self.context.get("cookie_auth"):
            data["user_id"] = int(token[api_settings.USER_ID_CLAIM])
        return data


class RegistrationSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=User.Role.choices)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    class Meta:
        model = User
        fields = ("id", "first_name", "last_name", "email", "role", "password", "password_confirm")

    def validate_email(self, value):
        email = User.objects.normalize_email(value)
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError({"password_confirm": "The passwords do not match."})
        candidate = User(
            email=attrs["email"], first_name=attrs["first_name"], last_name=attrs.get("last_name", "")
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                user = User.objects.create_user(**validated_data)
                UserProfile.objects.create(user=user)
                return user
        except IntegrityError as exc:
            if User.objects.filter(email__iexact=validated_data["email"]).exists():
                raise serializers.ValidationError({"email": "An account with this email already exists."}) from exc
            raise


class ProfileSerializer(serializers.ModelSerializer):
    headline = serializers.CharField(source="profile.headline", max_length=150, allow_blank=True, required=False)
    location = serializers.CharField(source="profile.location", max_length=120, allow_blank=True, required=False)
    education = serializers.CharField(source="profile.education", max_length=250, allow_blank=True, required=False)
    bio = serializers.CharField(source="profile.bio", max_length=2000, allow_blank=True, required=False)

    class Meta:
        model = User
        fields = ("id", "email", "role", "first_name", "last_name", "headline", "location", "education", "bio")
        read_only_fields = ("id", "email", "role")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not hasattr(instance, "profile"):
            data.update(headline="", location="", education="", bio="")
        return data

    @transaction.atomic
    def update(self, instance, validated_data):
        instance = User.objects.select_for_update().get(pk=instance.pk)
        profile_data = validated_data.pop("profile", {})
        if validated_data:
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save(update_fields=validated_data.keys())
        profile, _ = UserProfile.objects.update_or_create(user=instance, defaults=profile_data)
        instance.profile = profile
        return instance
