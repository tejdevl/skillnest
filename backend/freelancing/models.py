from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone

from .currencies import DEFAULT_PROJECT_CURRENCY, validate_project_currency


class ProjectQuerySet(models.QuerySet):
    def not_deleted(self):
        return self.filter(deleted_at__isnull=True)

    def public(self):
        return self.not_deleted().filter(
            status=Project.Status.OPEN, proposal_deadline__gte=timezone.localdate(), is_moderated=False,
        )

    def with_opening_history(self):
        from moderation.models import AuditLog, ReportTarget

        return self.annotate(
            has_accepted_proposal=Exists(Proposal.objects.filter(project_id=OuterRef("pk"), status=Proposal.Status.ACCEPTED)),
            # Restoring an archive to CANCELLED does not create a new staff hold.
            staff_cancelled=Exists(AuditLog.outstanding(
                ReportTarget.PROJECT, OuterRef("pk"), "listing_status", "project_release",
                after__status=Project.Status.CANCELLED,
            ).exclude(before__contains={"status": Project.Status.ARCHIVED})),
        )


class Project(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
        ARCHIVED = "ARCHIVED", "Archived"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_projects")
    title = models.CharField(max_length=150)
    description = models.TextField(max_length=8000)
    category = models.CharField(max_length=80)
    required_skills = models.ManyToManyField("skills.Skill", related_name="projects", blank=True)
    budget_min = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    budget_max = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default=DEFAULT_PROJECT_CURRENCY, validators=[validate_project_currency])
    proposal_deadline = models.DateField()
    delivery_days = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(max_length=11, choices=Status.choices, default=Status.DRAFT)
    archived_from_status = models.CharField(max_length=11, choices=Status.choices, null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True, editable=False)
    is_moderated = models.BooleanField(default=False)
    opened_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProjectQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["status", "proposal_deadline"], name="project_status_deadline_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(budget_min__gt=0, budget_max__gte=F("budget_min")), name="project_valid_budget"),
            models.CheckConstraint(condition=Q(delivery_days__gte=1), name="project_positive_duration"),
        ]

    def __str__(self):
        return self.title

    def opening_block(self):
        if self.deleted_at is not None:
            return "A deleted project cannot be opened for proposals."
        if self.status == self.Status.OPEN and self.proposal_deadline >= timezone.localdate():
            return "This project is already open for proposals."
        if self.status not in {self.Status.DRAFT, self.Status.CANCELLED, self.Status.OPEN}:
            return "Only drafts, cancelled projects and expired open projects can be opened for proposals."
        if self.is_moderated and self.status != self.Status.DRAFT:
            return "A project hidden by staff moderation cannot be opened for proposals."
        if hasattr(self, "contract"):
            return "A project with a contract cannot be opened for proposals."
        if hasattr(self, "staff_cancelled"):
            accepted, staff_cancelled = self.has_accepted_proposal, self.staff_cancelled
        else:
            accepted, staff_cancelled = Project.objects.with_opening_history().values_list(
                "has_accepted_proposal", "staff_cancelled",
            ).get(pk=self.pk)
        if staff_cancelled:
            return "A project cancelled by staff cannot be reopened."
        if accepted:
            return "This project has an accepted proposal without a contract. Contact support to review its history."
        return None

    def status_options(self):
        if self.deleted_at is not None:
            return []
        options = {
            self.Status.DRAFT: [self.Status.ARCHIVED],
            self.Status.OPEN: [self.Status.CANCELLED],
            self.Status.CANCELLED: [self.Status.ARCHIVED],
            self.Status.COMPLETED: [self.Status.ARCHIVED],
        }.get(self.status, [])
        if self.opening_block() is None:
            options.insert(0, self.Status.OPEN)
        return options

    def set_status(self, status, *, proposal_deadline=None):
        fields = ["status", "opened_at", "updated_at"]
        if proposal_deadline is not None:
            self.proposal_deadline = proposal_deadline
            fields.append("proposal_deadline")
        if status == self.Status.ARCHIVED or self.status == self.Status.ARCHIVED:
            self.archived_from_status = self.status if status == self.Status.ARCHIVED else None
            fields.append("archived_from_status")
        self.status = status
        if status == self.Status.OPEN:
            self.opened_at = timezone.now()
        self.save(update_fields=fields)


class Proposal(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        SHORTLISTED = "SHORTLISTED", "Shortlisted"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"

    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="proposals")
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="project_proposals",
        limit_choices_to={"role": "MEMBER"},
    )
    bid_amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    duration_days = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    description = models.TextField(max_length=5000)
    status = models.CharField(max_length=11, choices=Status.choices, default=Status.SUBMITTED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["project", "applicant"], name="project_one_proposal_per_member"),
            models.UniqueConstraint(
                fields=["project"], condition=Q(status="ACCEPTED"), name="project_one_accepted_proposal",
            ),
            models.CheckConstraint(condition=Q(bid_amount__gt=0, duration_days__gte=1), name="proposal_valid_terms"),
        ]

    def __str__(self):
        return f"Proposal {self.pk} for {self.project}"

    def review_options(self):
        if self.project.deleted_at is not None or self.project.status != Project.Status.OPEN:
            return []
        return {
            self.Status.SUBMITTED: [self.Status.SHORTLISTED, self.Status.ACCEPTED, self.Status.REJECTED],
            self.Status.SHORTLISTED: [self.Status.ACCEPTED, self.Status.REJECTED],
        }.get(self.status, [])

    @property
    def can_message(self):
        if self.status == self.Status.ACCEPTED:
            return hasattr(self, "contract")
        return self.project.deleted_at is None and self.project.status == Project.Status.OPEN and self.status in {
            self.Status.SUBMITTED, self.Status.SHORTLISTED,
        }


class Contract(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"

    project = models.OneToOneField(Project, on_delete=models.PROTECT, related_name="contract")
    proposal = models.OneToOneField(Proposal, on_delete=models.PROTECT, related_name="contract")
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"Contract {self.pk} for {self.project}"


class WorkSubmission(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Awaiting review"
        REVISION_REQUESTED = "REVISION_REQUESTED", "Revision requested"
        APPROVED = "APPROVED", "Approved"

    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="submissions")
    notes = models.TextField(max_length=5000)
    delivery_links = models.JSONField()
    status = models.CharField(max_length=18, choices=Status.choices, default=Status.SUBMITTED)
    revision_notes = models.TextField(max_length=5000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["contract"], condition=Q(status="SUBMITTED"), name="contract_one_pending_submission",
            ),
        ]

    def __str__(self):
        return f"Submission {self.pk} for {self.contract}"


class SavedProject(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_projects")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="bookmarks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["user", "project"], name="project_one_bookmark_per_user")]
