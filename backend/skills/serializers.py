from rest_framework import serializers

from config.serializers import TextField

from .models import Skill


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ("id", "name")


class SkillNameField(TextField):
    def to_internal_value(self, data):
        return Skill.normalize_name(super().to_internal_value(data))


class SkillCreateSerializer(serializers.Serializer):
    name = SkillNameField(max_length=60)


class SkillSearchSerializer(serializers.Serializer):
    search = SkillNameField(max_length=60, required=False, allow_blank=True)
