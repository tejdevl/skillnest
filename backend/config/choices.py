from django.db import models


class WorkMode(models.TextChoices):
    ONSITE = "ONSITE", "On-site"
    HYBRID = "HYBRID", "Hybrid"
    REMOTE = "REMOTE", "Remote"
