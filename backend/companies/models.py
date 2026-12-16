import re
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, URLValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.text import slugify

from .images import company_image_path


website_url_validator = URLValidator(schemes=["http", "https"])
MIN_FOUNDED_YEAR = 1000


def parse_founded_year(value):
    if not re.fullmatch(r"[0-9]{4}", str(value)):
        raise ValidationError("Enter a four-digit year.")
    return int(value)


def validate_founded_year(value):
    if value > timezone.now().year:
        raise ValidationError("Founded year cannot be in the future.")


class Company(models.Model):
    class Size(models.TextChoices):
        SOLO = "1", "1 employee"
        SMALL = "2-10", "2–10 employees"
        GROWING = "11-50", "11–50 employees"
        MEDIUM = "51-200", "51–200 employees"
        LARGE = "201-500", "201–500 employees"
        ENTERPRISE = "501-1000", "501–1,000 employees"
        GLOBAL = "1001+", "1,001+ employees"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="companies",
        limit_choices_to={"role": "RECRUITER"},
    )
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=130, unique=True, editable=False)
    description = models.TextField(max_length=5000, blank=True)
    industry = models.CharField(max_length=100)
    company_size = models.CharField(max_length=8, choices=Size.choices, blank=True)
    founded_year = models.PositiveSmallIntegerField(
        blank=True, null=True, validators=[MinValueValidator(MIN_FOUNDED_YEAR), validate_founded_year]
    )
    location = models.CharField(max_length=150)
    website = models.URLField(blank=True, validators=[website_url_validator])
    logo = models.ImageField(upload_to=company_image_path, max_length=255, blank=True)
    cover_image = models.ImageField(upload_to=company_image_path, max_length=255, blank=True)
    is_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_moderated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = [Lower("name"), "pk"]
        permissions = [("verify_company", "Can verify company")]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            name = slugify(self.name)[:90].rstrip("-") or "company"
            self.slug = f"{name}-{uuid4().hex}"
        return super().save(*args, **kwargs)
