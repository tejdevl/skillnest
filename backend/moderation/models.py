from django.conf import settings
from django.db import models
from django.db.models import Q


class ReportTarget(models.TextChoices):
    COMPANY = "company", "Company"
    JOB = "job", "Job"
    PROJECT = "project", "Project"
    REVIEW = "review", "Review"
    MESSAGE = "message", "Message"


def single_report_target():
    condition = Q()
    for target in ReportTarget.values:
        condition |= Q(target_kind=target, **{f"{kind}__isnull": kind != target for kind in ReportTarget.values})
    return condition


class Report(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RESOLVED = "RESOLVED", "Resolved"
        DISMISSED = "DISMISSED", "Dismissed"

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="filed_reports")
    target_kind = models.CharField(max_length=12, choices=ReportTarget.choices)
    company = models.ForeignKey("companies.Company", null=True, on_delete=models.PROTECT, related_name="reports")
    job = models.ForeignKey("jobs.Job", null=True, on_delete=models.PROTECT, related_name="+")
    project = models.ForeignKey("freelancing.Project", null=True, on_delete=models.PROTECT, related_name="+")
    review = models.ForeignKey("reviews.Review", null=True, on_delete=models.PROTECT, related_name="+")
    message = models.ForeignKey("messaging.Message", null=True, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=1000)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PENDING)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    resolution_reason = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        permissions = [
            ("moderate_content", "Can moderate content"),
            ("view_message_evidence", "Can access explicitly reported message evidence"),
        ]
        indexes = [
            models.Index(fields=["status", "-created_at", "-id"], name="report_status_queue"),
            models.Index(fields=["reporter", "-created_at", "-id"], name="report_owner_history"),
        ]
        constraints = [
            models.CheckConstraint(condition=single_report_target(), name="report_exact_target"),
            *[
                models.UniqueConstraint(
                    fields=["reporter", target], condition=Q(**{f"{target}__isnull": False}),
                    name=f"report_once_per_{target}",
                )
                for target in ReportTarget.values
            ],
        ]

    @property
    def target_id(self):
        return getattr(self, f"{self.target_kind}_id")


class AuditLog(models.Model):
    @classmethod
    def outstanding(cls, kind, target_id, action, release, **criteria):
        # A release only clears earlier events on this exact target.
        released = cls.objects.filter(target_kind=kind, target_id=models.OuterRef("target_id"),
                                      action=release, pk__gt=models.OuterRef("pk"))
        return cls.objects.filter(target_kind=kind, target_id=target_id, action=action, **criteria).filter(
            ~models.Exists(released)
        )

    @classmethod
    def retirement(cls, user_id):
        return cls.outstanding("user", user_id, "account_retired", "account_unretired")

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=36)
    target_kind = models.CharField(max_length=12)
    target_id = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=1000)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        permissions = [
            ("view_dashboard", "Can view aggregate dashboard statistics"),
            ("manage_account_status", "Can activate or deactivate ordinary accounts"),
        ]
        indexes = [models.Index(fields=["-created_at", "-id"], name="audit_latest_first")]


class Announcement(models.Model):
    title = models.CharField(max_length=150)
    body = models.TextField(max_length=2000)
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]

    def __str__(self):
        return self.title
