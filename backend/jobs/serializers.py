from rest_framework import serializers

from companies.models import Company
from config.serializers import TextField
from skills.models import Skill

from .models import Job, today
from .workflow import job_restore_block


class JobCompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ("slug", "name", "logo", "is_verified")


class JobSummarySerializer(serializers.ModelSerializer):
    company = JobCompanySerializer(read_only=True)
    required_skills = serializers.SlugRelatedField(slug_field="name", many=True, read_only=True)

    class Meta:
        model = Job
        fields = (
            "id", "company", "title", "required_skills", "location", "work_mode", "employment_type",
            "experience", "salary_min", "salary_max", "salary_period", "currency", "vacancies",
            "deadline", "published_at",
        )


class JobDetailSerializer(JobSummarySerializer):
    class Meta(JobSummarySerializer.Meta):
        fields = JobSummarySerializer.Meta.fields + ("description", "requirements")


class ManagedJobSerializer(JobDetailSerializer):
    company_active = serializers.BooleanField(source="company.is_active", read_only=True)
    company_moderated = serializers.BooleanField(source="company.is_moderated", read_only=True)
    application_count = serializers.IntegerField(read_only=True)
    status_options = serializers.ListField(read_only=True)
    can_restore = serializers.SerializerMethodField()

    def get_can_restore(self, job):
        return job_restore_block(job) is None

    class Meta(JobDetailSerializer.Meta):
        fields = JobDetailSerializer.Meta.fields + (
            "status", "company_active", "company_moderated", "application_count", "status_options",
            "created_at", "updated_at", "is_moderated", "can_restore",
        )


class JobWriteSerializer(serializers.ModelSerializer):
    company = serializers.SlugRelatedField(slug_field="slug", queryset=Company.objects.none())
    title = TextField(max_length=150)
    description = TextField(max_length=8000)
    requirements = TextField(max_length=8000)
    location = TextField(max_length=150)
    required_skills = serializers.ListField(child=TextField(max_length=60), max_length=20, required=False)
    currency = serializers.RegexField(r"\A[A-Za-z]{3}\Z", allow_blank=True, required=False)

    class Meta:
        model = Job
        fields = (
            "company", "title", "description", "requirements", "required_skills", "location",
            "work_mode", "employment_type", "experience", "salary_min", "salary_max", "salary_period",
            "currency", "vacancies", "deadline",
        )

    def get_fields(self):
        fields = super().get_fields()
        fields["company"].queryset = Company.objects.filter(owner=self.context["request"].user, is_active=True)
        return fields

    def validate_currency(self, value):
        return value.upper()

    def validate_deadline(self, value):
        if value < today() and (self.instance is None or value != self.instance.deadline):
            raise serializers.ValidationError("Enter a deadline of today or later.")
        return value

    def validate(self, attrs):
        if self.instance and "company" in attrs and attrs["company"].pk != self.instance.company_id:
            raise serializers.ValidationError({"company": "A job cannot move between companies."})

        def value(name, default=None):
            return attrs.get(name, getattr(self.instance, name, default))

        minimum, maximum = value("salary_min"), value("salary_max")
        currency, period = value("currency", ""), value("salary_period", "")
        if any((minimum is not None, maximum is not None, currency, period)):
            if minimum is None or maximum is None or not currency or not period:
                raise serializers.ValidationError("Provide both salary amounts, a currency, and a salary period together.")
            if minimum > maximum:
                raise serializers.ValidationError({"salary_max": "Maximum salary must be at least the minimum salary."})
        return attrs

    def save(self, **kwargs):
        if "required_skills" in self.validated_data:
            kwargs["required_skills"] = Skill.resolve_names(self.validated_data["required_skills"])
        return super().save(**kwargs)


class JobStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Job.Status.choices)


class JobFiltersSerializer(serializers.Serializer):
    company = TextField(max_length=130, required=False)
    location = TextField(max_length=150, required=False)
    skill = TextField(max_length=60, required=False)
    work_mode = serializers.ChoiceField(choices=Job.WorkMode.choices, required=False)
    employment_type = serializers.ChoiceField(choices=Job.EmploymentType.choices, required=False)
    experience = serializers.IntegerField(min_value=0, max_value=32767, required=False)

    def apply(self, queryset):
        for key, value in self.validated_data.items():
            field = {
                "company": "company__slug",
                "skill": "required_skills__key",
                "location": "location__icontains",
                "experience": "experience__lte",
            }.get(key, key)
            if key == "skill":
                value = " ".join(value.split()).casefold()
            queryset = queryset.filter(**{field: value})
        return queryset
