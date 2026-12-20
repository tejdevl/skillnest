from django.core.exceptions import ValidationError
from rest_framework import serializers

from config.serializers import TextField

from .images import clean_company_image
from .models import Company, MIN_FOUNDED_YEAR, parse_founded_year, validate_founded_year, website_url_validator


class CompanyImageField(serializers.FileField):
    def to_internal_value(self, data):
        upload = super().to_internal_value(data)
        try:
            return clean_company_image(upload)
        except ValidationError as error:
            raise serializers.ValidationError(error.messages) from error


class FoundedYearField(serializers.IntegerField):
    def to_internal_value(self, data):
        try:
            return parse_founded_year(data)
        except ValidationError as error:
            raise serializers.ValidationError(error.messages) from error


class CompanySerializer(serializers.ModelSerializer):
    job_count = serializers.IntegerField(read_only=True)
    report_count = serializers.IntegerField(read_only=True)
    name = TextField(max_length=150)
    industry = TextField(max_length=100)
    location = TextField(max_length=150)
    founded_year = FoundedYearField(
        required=False, allow_null=True, min_value=MIN_FOUNDED_YEAR, validators=[validate_founded_year]
    )
    website = serializers.URLField(
        required=False, allow_blank=True, max_length=200, validators=[website_url_validator]
    )
    logo = CompanyImageField(required=False, allow_null=True)
    cover_image = CompanyImageField(required=False, allow_null=True)

    class Meta:
        model = Company
        fields = (
            "id", "slug", "name", "description", "industry", "company_size", "founded_year",
            "location", "website", "logo", "cover_image", "is_verified", "is_active", "is_moderated",
            "created_at", "updated_at", "job_count", "report_count",
        )
        read_only_fields = ("slug", "is_verified", "is_active", "is_moderated", "created_at", "updated_at")

    def validate(self, attrs):
        if self.instance is None:
            return attrs

        errors = {}
        for field in ("name", "industry", "location", "founded_year", "website"):
            if field not in attrs:
                try:
                    self.fields[field].run_validation(getattr(self.instance, field))
                except serializers.ValidationError as error:
                    errors[field] = error.detail
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def update(self, instance, validated_data):
        if validated_data:
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save(update_fields=[*validated_data, "updated_at"])
        return instance
