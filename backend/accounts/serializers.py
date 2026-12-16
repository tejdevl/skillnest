from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from config.choices import WorkMode
from config.serializers import TextField
from skills.models import Skill
from skills.serializers import SkillSerializer

from .avatars import avatar_version, clean_avatar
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

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["session_version"] = user.session_version
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        if self.context.get("cookie_auth"):
            data["user"] = ProfileSerializer(self.user).data
        return data


class RotatingRefreshSerializer(TokenRefreshSerializer):
    @transaction.atomic
    def validate(self, attrs):
        token = lock_refresh_token(attrs["refresh"])
        user = User.objects.get(pk=token[api_settings.USER_ID_CLAIM])
        if not user.is_active or token.get("session_version", 0) != user.session_version:
            raise TokenError("This session has been revoked.")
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


class AvatarUploadSerializer(serializers.Serializer):
    image = serializers.FileField()
    x = serializers.DecimalField(max_digits=4, decimal_places=3, min_value=0, max_value=1, default=Decimal("0.5"))
    y = serializers.DecimalField(max_digits=4, decimal_places=3, min_value=0, max_value=1, default=Decimal("0.5"))
    zoom = serializers.DecimalField(max_digits=4, decimal_places=3, min_value=1, max_value=3, default=Decimal("1"))

    def validate(self, attrs):
        try:
            image = clean_avatar(attrs["image"], attrs["x"], attrs["y"], attrs["zoom"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"image": exc.messages}) from exc
        return {"image": image}


class ProfileLinkField(serializers.URLField):
    default_validators = [URLValidator(schemes=["http", "https"])]

    def __init__(self, name, **kwargs):
        super().__init__(source=f"profile.{name}", max_length=254, allow_blank=True, required=False, **kwargs)


class ProfileSerializer(serializers.ModelSerializer):
    headline = serializers.CharField(source="profile.headline", max_length=150, allow_blank=True, required=False)
    location = serializers.CharField(source="profile.location", max_length=120, allow_blank=True, required=False)
    education = serializers.CharField(source="profile.education", max_length=250, allow_blank=True, required=False)
    bio = serializers.CharField(source="profile.bio", max_length=2000, allow_blank=True, required=False)
    github_url = ProfileLinkField("github_url")
    linkedin_url = ProfileLinkField("linkedin_url")
    portfolio_url = ProfileLinkField("portfolio_url")
    availability = serializers.ChoiceField(
        source="profile.availability", choices=UserProfile.Availability.choices, allow_blank=True, required=False,
    )
    avatar_version = serializers.SerializerMethodField()
    experience_years = serializers.IntegerField(
        source="profile.experience_years", min_value=0, max_value=80, allow_null=True, required=False,
    )
    preferred_location = TextField(source="profile.preferred_location", max_length=150, allow_blank=True, required=False)
    preferred_work_mode = serializers.ChoiceField(
        source="profile.preferred_work_mode", choices=WorkMode.choices, allow_blank=True, required=False,
    )
    skill_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=2**63 - 1),
        max_length=50, write_only=True, required=False,
    )

    class Meta:
        model = User
        fields = (
            "id", "email", "role", "first_name", "last_name", "headline", "location", "education", "bio",
            "experience_years", "preferred_location", "preferred_work_mode", "skill_ids", "is_staff", "is_superuser",
            "github_url", "linkedin_url", "portfolio_url", "availability", "avatar_version",
        )
        read_only_fields = ("id", "email", "role", "is_staff", "is_superuser")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        profile = getattr(instance, "profile", None)
        if profile is None:
            data.update(headline="", location="", education="", bio="", github_url="", linkedin_url="", portfolio_url="", availability="")
        if instance.role == User.Role.MEMBER:
            data.update(
                experience_years=profile.experience_years if profile else None,
                preferred_location=profile.preferred_location if profile else "",
                preferred_work_mode=profile.preferred_work_mode if profile else "",
                skills=SkillSerializer(profile.skills.all() if profile else [], many=True).data,
            )
        else:
            for field in ("experience_years", "preferred_location", "preferred_work_mode"):
                data.pop(field, None)
        return data

    def get_avatar_version(self, instance):
        return avatar_version(getattr(instance, "profile", None))

    def validate(self, attrs):
        member_fields = {"experience_years", "preferred_location", "preferred_work_mode"}
        if self.instance.role != User.Role.MEMBER and (
            member_fields.intersection(attrs.get("profile", {})) or "skill_ids" in attrs
        ):
            raise serializers.ValidationError("Career preferences and skills can only be edited by members.")
        if "skill_ids" in attrs:
            ids = set(attrs["skill_ids"])
            skills = Skill.objects.in_bulk(ids)
            if ids - skills.keys():
                raise serializers.ValidationError({"skill_ids": "Select existing skills from the catalog."})
            attrs["skill_ids"] = skills.values()
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        instance = User.objects.select_for_update().get(pk=instance.pk)
        profile_data = validated_data.pop("profile", {})
        skills = validated_data.pop("skill_ids", None)
        if validated_data:
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save(update_fields=validated_data.keys())
        profile, _ = UserProfile.objects.update_or_create(user=instance, defaults=profile_data)
        if skills is not None:
            profile.skills.set(skills)
        instance.profile = profile
        return instance
