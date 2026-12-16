from rest_framework import serializers

from config.serializers import TextField
from jobs.models import Job
from jobs.serializers import JobCompanySerializer
from skills.matching import profile_skill_ids, skill_match

from .models import Application
from .resumes import validate_resume


class ApplicationJobSerializer(serializers.ModelSerializer):
    company = JobCompanySerializer(read_only=True)
    is_public = serializers.BooleanField(read_only=True)

    class Meta:
        model = Job
        fields = ("id", "title", "company", "is_public")


class ApplicationSerializer(serializers.ModelSerializer):
    job = ApplicationJobSerializer(read_only=True)
    can_withdraw = serializers.BooleanField(read_only=True)

    class Meta:
        model = Application
        fields = ("id", "job", "status", "cover_letter", "can_withdraw", "can_message", "created_at", "updated_at")


class ApplicantSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="applicant.get_full_name", read_only=True)
    email = serializers.EmailField(source="applicant.email", read_only=True)
    status_options = serializers.ListField(source="review_options", read_only=True)
    skill_match = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = (
            "id", "name", "email", "status", "cover_letter", "status_options", "created_at", "updated_at", "skill_match",
            "can_message",
        )

    def get_skill_match(self, application):
        return skill_match(application.job, profile_skill_ids(application.applicant))


class ApplySerializer(serializers.Serializer):
    job = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    resume = serializers.FileField(validators=[validate_resume], write_only=True)
    cover_letter = TextField(max_length=5000, allow_blank=True, default="")


class ReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Application.Status.choices)
