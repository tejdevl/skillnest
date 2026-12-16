from collections.abc import Mapping

from rest_framework import serializers

from config.serializers import TextField

from .models import AuditLog, Report, ReportTarget


class StrictInput(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            unknown = set(data) - self.fields.keys()
            if unknown:
                raise serializers.ValidationError({field: "Unknown field." for field in sorted(unknown)})
        return super().to_internal_value(data)


class ReasonInput(StrictInput):
    reason = TextField(max_length=1000)


class ReportInput(ReasonInput):
    target_type = serializers.ChoiceField(choices=ReportTarget.choices)
    target_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class DecisionInput(ReasonInput):
    action = serializers.ChoiceField(choices=["dismiss", "resolve", "hide"])


class ModerationInput(ReasonInput):
    hidden = serializers.BooleanField()


class VerificationInput(ReasonInput):
    verified = serializers.BooleanField()


class AccountStateInput(ReasonInput):
    active = serializers.BooleanField()


class ReportSerializer(serializers.ModelSerializer):
    target_type = serializers.CharField(source="target_kind")
    target_id = serializers.IntegerField()

    class Meta:
        model = Report
        fields = ("id", "target_type", "target_id", "status", "reason", "created_at", "resolved_at")


class StaffReportSerializer(ReportSerializer):
    reporter_id = serializers.IntegerField()
    resolved_by_id = serializers.IntegerField()
    subject = serializers.SerializerMethodField()

    class Meta(ReportSerializer.Meta):
        fields = ReportSerializer.Meta.fields + ("reporter_id", "resolved_by_id", "subject", "resolution_reason")

    def get_subject(self, report):
        if report.target_kind == ReportTarget.MESSAGE:
            return "Reported message"
        if report.target_kind == ReportTarget.REVIEW:
            return f"Review #{report.target_id}"
        target = getattr(report, report.target_kind)
        return target.name if report.target_kind == ReportTarget.COMPANY else target.title


class AuditSerializer(serializers.ModelSerializer):
    actor_id = serializers.IntegerField()

    class Meta:
        model = AuditLog
        fields = ("id", "actor_id", "action", "target_kind", "target_id", "reason", "before", "after", "created_at")
