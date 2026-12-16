from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac

from applications.resumes import resume_storage
from config.choices import WorkMode

from .avatars import avatar_path
from .managers import UserManager


class User(AbstractUser):
    class Role(models.TextChoices):
        MEMBER = "MEMBER", "Member"
        RECRUITER = "RECRUITER", "Recruiter"

    username = None
    email = models.EmailField("email address", unique=True)
    role = models.CharField(max_length=9, choices=Role.choices, default=Role.MEMBER)
    session_version = models.PositiveBigIntegerField(default=0, editable=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        constraints = [models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique")]

    def clean(self):
        super().clean()
        self.email = type(self).objects.normalize_email(self.email)

    def save(self, *args, **kwargs):
        self.email = type(self).objects.normalize_email(self.email)
        return super().save(*args, **kwargs)

    def _get_session_auth_hash(self, secret=None):
        if self.session_version == 0:
            return super()._get_session_auth_hash(secret)
        return salted_hmac(
            "skillnest.account.session", f"{self.password}:{self.session_version}", secret=secret, algorithm="sha256",
        ).hexdigest()


class UserProfile(models.Model):
    class Availability(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        LIMITED = "LIMITED", "Limited availability"
        UNAVAILABLE = "UNAVAILABLE", "Unavailable"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    headline = models.CharField(max_length=150, blank=True)
    location = models.CharField(max_length=120, blank=True)
    education = models.CharField(max_length=250, blank=True)
    bio = models.TextField(max_length=2000, blank=True)
    skills = models.ManyToManyField("skills.Skill", related_name="member_profiles", blank=True)
    experience_years = models.PositiveSmallIntegerField(
        blank=True, null=True, validators=[MaxValueValidator(80)],
    )
    preferred_location = models.CharField(max_length=150, blank=True)
    preferred_work_mode = models.CharField(max_length=8, choices=WorkMode.choices, blank=True)
    avatar = models.ImageField(storage=resume_storage, upload_to=avatar_path, blank=True)
    github_url = models.URLField(max_length=254, blank=True)
    linkedin_url = models.URLField(max_length=254, blank=True)
    portfolio_url = models.URLField(max_length=254, blank=True)
    availability = models.CharField(max_length=11, choices=Availability.choices, blank=True)


class DemoDataset(models.Model):
    key = models.CharField(max_length=40, primary_key=True)
    records = models.JSONField(default=dict)
