from decimal import Decimal
from urllib.parse import urlsplit

from django.utils import timezone
from rest_framework import serializers

from config.serializers import TextField
from skills.matching import profile_skill_ids, skill_match
from skills.models import Skill

from .currencies import DEFAULT_PROJECT_CURRENCY, validate_project_currency
from .deletion import deletion_policy
from .models import Contract, Project, Proposal, WorkSubmission


class CurrencyField(serializers.RegexField):
    def __init__(self, **kwargs):
        super().__init__(r"\A[A-Za-z]{3}\Z", validators=[validate_project_currency], **kwargs)

    def to_internal_value(self, data):
        return super().to_internal_value(data).upper()


class PublicNameSerializer(serializers.Serializer):
    name = serializers.SerializerMethodField()

    def get_name(self, user):
        return user.get_full_name() or "SkillNest user"


class ProjectSummarySerializer(serializers.ModelSerializer):
    owner = PublicNameSerializer(read_only=True)
    required_skills = serializers.SlugRelatedField(slug_field="name", many=True, read_only=True)

    class Meta:
        model = Project
        fields = (
            "id", "owner", "title", "category", "required_skills", "budget_min", "budget_max",
            "currency", "proposal_deadline", "delivery_days", "opened_at",
        )


class ProjectDetailSerializer(ProjectSummarySerializer):
    class Meta(ProjectSummarySerializer.Meta):
        fields = ProjectSummarySerializer.Meta.fields + ("description",)


class ManagedProjectSerializer(ProjectDetailSerializer):
    proposal_count = serializers.IntegerField(read_only=True)
    contract_id = serializers.IntegerField(source="contract.pk", read_only=True, allow_null=True)
    status_options = serializers.ListField(read_only=True)
    deletion = serializers.SerializerMethodField()

    def get_deletion(self, project):
        return deletion_policy(project)

    class Meta(ProjectDetailSerializer.Meta):
        fields = ProjectDetailSerializer.Meta.fields + (
            "status", "status_options", "proposal_count", "contract_id", "created_at", "updated_at",
            "is_moderated", "deleted_at", "deletion",
        )


class ProjectWriteSerializer(serializers.ModelSerializer):
    title = TextField(max_length=150)
    description = TextField(max_length=8000)
    category = TextField(max_length=80)
    currency = CurrencyField(default=DEFAULT_PROJECT_CURRENCY)
    required_skills = serializers.ListField(child=TextField(max_length=60), max_length=20, required=False)

    class Meta:
        model = Project
        fields = (
            "title", "description", "category", "required_skills", "budget_min", "budget_max",
            "currency", "proposal_deadline", "delivery_days",
        )

    def validate_proposal_deadline(self, value):
        if value < timezone.localdate() and (self.instance is None or value != self.instance.proposal_deadline):
            raise serializers.ValidationError("Enter a proposal deadline of today or later.")
        return value

    def validate(self, attrs):
        minimum = attrs.get("budget_min", getattr(self.instance, "budget_min", None))
        maximum = attrs.get("budget_max", getattr(self.instance, "budget_max", None))
        if maximum < minimum:
            raise serializers.ValidationError({"budget_max": "Maximum budget must be at least the minimum."})
        if self.instance and any(
            field in attrs and attrs[field] != getattr(self.instance, field)
            for field in ("budget_min", "budget_max", "currency")
        ) and self.instance.proposals.exists():
            raise serializers.ValidationError("Budget and currency are fixed once a proposal has been submitted.")
        return attrs

    def save(self, **kwargs):
        if "required_skills" in self.validated_data:
            kwargs["required_skills"] = Skill.resolve_names(self.validated_data["required_skills"])
        return super().save(**kwargs)


class ProjectFiltersSerializer(serializers.Serializer):
    search = TextField(max_length=150, required=False)
    category = TextField(max_length=80, required=False)
    skill = TextField(max_length=60, required=False)
    currency = CurrencyField(required=False)
    min_budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False)
    max_budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False)

    def validate(self, attrs):
        minimum, maximum = attrs.get("min_budget"), attrs.get("max_budget")
        if (minimum is not None or maximum is not None) and "currency" not in attrs:
            raise serializers.ValidationError({"currency": "Enter a currency to filter by budget."})
        if minimum is not None and maximum is not None and minimum > maximum:
            raise serializers.ValidationError({"max_budget": "Maximum budget must be at least the minimum."})
        return attrs

    def apply(self, queryset):
        fields = {
            "category": "category__iexact", "skill": "required_skills__key",
            "currency": "currency", "min_budget": "budget_max__gte", "max_budget": "budget_min__lte",
        }
        return queryset.filter(**{
            fields[key]: " ".join(value.split()).casefold() if key == "skill" else value
            for key, value in self.validated_data.items() if key in fields
        })


class ProjectStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Project.Status.choices)
    proposal_deadline = serializers.DateField(required=False)

    def validate(self, attrs):
        if "proposal_deadline" in attrs and attrs["status"] != Project.Status.OPEN:
            raise serializers.ValidationError({"proposal_deadline": "Send a deadline only when opening a project."})
        return attrs


class ProjectDeleteSerializer(serializers.Serializer):
    title = TextField(trim_whitespace=False, max_length=150)
    mode = serializers.ChoiceField(choices=("permanent", "soft"))


class ProposalStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Proposal.Status.choices)


class ProposalWriteSerializer(serializers.ModelSerializer):
    description = TextField(max_length=5000)

    class Meta:
        model = Proposal
        fields = ("bid_amount", "duration_days", "description")

    def validate_bid_amount(self, value):
        project = self.context["project"]
        if not project.budget_min <= value <= project.budget_max:
            raise serializers.ValidationError("Enter a bid within the project's budget range.")
        return value


class ProposalSerializer(serializers.ModelSerializer):
    applicant = PublicNameSerializer(read_only=True)
    project_title = serializers.CharField(source="project.title", read_only=True)
    currency = serializers.CharField(source="project.currency", read_only=True)
    contract_id = serializers.IntegerField(source="contract.pk", read_only=True, allow_null=True)
    review_options = serializers.ListField(read_only=True)

    class Meta:
        model = Proposal
        fields = (
            "id", "applicant", "project_id", "project_title", "currency", "bid_amount", "duration_days",
            "description", "status", "review_options", "contract_id", "created_at", "updated_at", "can_message",
        )


class OwnerProposalSerializer(ProposalSerializer):
    skill_match = serializers.SerializerMethodField()

    class Meta(ProposalSerializer.Meta):
        fields = ProposalSerializer.Meta.fields + ("skill_match",)

    def get_skill_match(self, proposal):
        return skill_match(proposal.project, profile_skill_ids(proposal.applicant))


class WorkSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkSubmission
        fields = ("id", "notes", "delivery_links", "status", "revision_notes", "created_at", "reviewed_at")


class ContractSerializer(serializers.ModelSerializer):
    owner = PublicNameSerializer(source="project.owner", read_only=True)
    freelancer = PublicNameSerializer(source="proposal.applicant", read_only=True)
    project_title = serializers.CharField(source="project.title", read_only=True)
    bid_amount = serializers.DecimalField(source="proposal.bid_amount", max_digits=12, decimal_places=2, read_only=True)
    duration_days = serializers.IntegerField(source="proposal.duration_days", read_only=True)
    currency = serializers.CharField(source="project.currency", read_only=True)
    is_owner = serializers.SerializerMethodField()

    def get_is_owner(self, contract):
        return contract.project.owner_id == self.context["request"].user.pk

    class Meta:
        model = Contract
        fields = (
            "id", "project_id", "project_title", "owner", "freelancer", "bid_amount", "currency",
            "duration_days", "is_owner", "status", "created_at", "completed_at", "participants",
        )

    participants = serializers.SerializerMethodField()

    def get_participants(self, contract):
        return {
            "owner_id": contract.project.owner_id,
            "freelancer_id": contract.proposal.applicant_id,
        }


class DeliveryURLField(serializers.URLField):
    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or parts.username is not None or "\\" in value:
            raise serializers.ValidationError("Enter an HTTP or HTTPS URL without embedded credentials.")
        return value


class SubmissionWriteSerializer(serializers.Serializer):
    notes = TextField(max_length=5000)
    delivery_links = serializers.ListField(child=DeliveryURLField(max_length=2048), min_length=1, max_length=5)


class SubmissionReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[WorkSubmission.Status.REVISION_REQUESTED, WorkSubmission.Status.APPROVED])
    revision_notes = TextField(max_length=5000, required=False)

    def validate(self, attrs):
        if attrs["status"] == WorkSubmission.Status.REVISION_REQUESTED and "revision_notes" not in attrs:
            raise serializers.ValidationError({"revision_notes": "Describe the revisions needed."})
        if attrs["status"] == WorkSubmission.Status.APPROVED and "revision_notes" in attrs:
            raise serializers.ValidationError({"revision_notes": "Revision notes apply only to revision requests."})
        return attrs
