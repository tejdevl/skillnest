from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from config.choices import WorkMode


def today():
    return timezone.localdate()


class JobQuerySet(models.QuerySet):
    def public(self):
        return self.filter(
            status=Job.Status.PUBLISHED, company__is_active=True, deadline__gte=today(),
            is_moderated=False, company__is_moderated=False,
        )

    def owned_by(self, user):
        return self.filter(company__owner=user)


class Job(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"
        CLOSED = "CLOSED", "Closed"
        ARCHIVED = "ARCHIVED", "Archived"

    WorkMode = WorkMode

    class EmploymentType(models.TextChoices):
        FULL_TIME = "FULL_TIME", "Full-time"
        PART_TIME = "PART_TIME", "Part-time"
        CONTRACT = "CONTRACT", "Contract"
        INTERNSHIP = "INTERNSHIP", "Internship"
        TEMPORARY = "TEMPORARY", "Temporary"

    class SalaryPeriod(models.TextChoices):
        HOURLY = "HOURLY", "Hourly"
        MONTHLY = "MONTHLY", "Monthly"
        YEARLY = "YEARLY", "Yearly"

    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT, related_name="jobs")
    title = models.CharField(max_length=150)
    description = models.TextField(max_length=8000)
    requirements = models.TextField(max_length=8000)
    required_skills = models.ManyToManyField("skills.Skill", related_name="jobs", blank=True)
    location = models.CharField(max_length=150)
    work_mode = models.CharField(max_length=8, choices=WorkMode.choices)
    employment_type = models.CharField(max_length=12, choices=EmploymentType.choices)
    experience = models.PositiveSmallIntegerField(default=0, help_text="Minimum years of experience.")
    salary_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    salary_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=3, blank=True, validators=[RegexValidator(r"^[A-Z]{3}\Z", "Enter a three-letter currency code.")])
    salary_period = models.CharField(max_length=8, blank=True, choices=SalaryPeriod.choices)
    vacancies = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    deadline = models.DateField()
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.DRAFT)
    is_moderated = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = JobQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["status", "deadline"], name="jobs_status_deadline_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(vacancies__gte=1), name="jobs_positive_vacancies"),
            models.CheckConstraint(
                condition=(
                    Q(salary_min__isnull=True, salary_max__isnull=True, currency="", salary_period="")
                    | (Q(salary_min__isnull=False, salary_max__isnull=False, salary_min__gte=0, salary_max__gte=F("salary_min"))
                       & ~Q(currency="") & ~Q(salary_period=""))
                ),
                name="jobs_consistent_salary_range",
            ),
        ]

    def __str__(self):
        return self.title

    def is_public(self):
        return (
            self.status == self.Status.PUBLISHED and self.company.is_active and self.deadline >= today()
            and not self.is_moderated and not self.company.is_moderated
        )

    def status_options(self):
        if not self.company.is_active:
            return []
        return {
            self.Status.DRAFT: [self.Status.PUBLISHED, self.Status.ARCHIVED],
            self.Status.PUBLISHED: [self.Status.CLOSED],
            self.Status.CLOSED: [self.Status.PUBLISHED, self.Status.ARCHIVED],
        }.get(self.status, [])

    def set_status(self, status):
        self.status = status
        if status == self.Status.PUBLISHED:
            self.published_at = timezone.now()
        self.save(update_fields=["status", "published_at", "updated_at"])


class SavedJob(models.Model):
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_jobs",
        limit_choices_to={"role": "MEMBER"},
    )
    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="bookmarks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["member", "job"], name="jobs_one_bookmark_per_member")]

    def __str__(self):
        return f"{self.member_id}: {self.job}"
