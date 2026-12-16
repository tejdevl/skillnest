from django.conf import settings
from django.db import models

from .resumes import resume_path, resume_storage


class Application(models.Model):
    class Status(models.TextChoices):
        APPLIED = "APPLIED", "Applied"
        SHORTLISTED = "SHORTLISTED", "Shortlisted"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    job = models.ForeignKey("jobs.Job", on_delete=models.PROTECT, related_name="applications")
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="job_applications",
        limit_choices_to={"role": "MEMBER"},
    )
    resume = models.FileField(storage=resume_storage, upload_to=resume_path, max_length=255)
    cover_letter = models.TextField(max_length=5000, blank=True)
    status = models.CharField(max_length=11, choices=Status.choices, default=Status.APPLIED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["job", "applicant"], name="applications_one_per_job")]

    def __str__(self):
        return f"Application {self.pk} for {self.job}"

    def can_withdraw(self):
        return self.status in {self.Status.APPLIED, self.Status.SHORTLISTED}

    @property
    def can_message(self):
        return (
            self.job.company.is_active and self.job.status != self.job.Status.ARCHIVED
            and self.status in {self.Status.APPLIED, self.Status.SHORTLISTED, self.Status.ACCEPTED}
        )

    def review_options(self):
        if not self.job.company.is_active or self.job.status == self.job.Status.ARCHIVED:
            return []
        return {
            self.Status.APPLIED: [self.Status.SHORTLISTED, self.Status.ACCEPTED, self.Status.REJECTED],
            self.Status.SHORTLISTED: [self.Status.ACCEPTED, self.Status.REJECTED],
        }.get(self.status, [])

    def set_status(self, status):
        self.status = status
        self.save(update_fields=["status", "updated_at"])
