from rest_framework import serializers

from config.serializers import TextField
from freelancing.serializers import PublicNameSerializer

from .models import Review


class ReviewIdentitySerializer(PublicNameSerializer):
    id = serializers.IntegerField(read_only=True)


class PublicReviewSerializer(serializers.ModelSerializer):
    reviewer = ReviewIdentitySerializer(read_only=True)

    class Meta:
        model = Review
        fields = ("id", "reviewer", "rating", "feedback", "created_at")


class ContractReviewSerializer(PublicReviewSerializer):
    recipient = ReviewIdentitySerializer(read_only=True)

    class Meta(PublicReviewSerializer.Meta):
        fields = PublicReviewSerializer.Meta.fields + ("recipient", "is_moderated")


class RatingField(serializers.IntegerField):
    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


class ReviewWriteSerializer(serializers.Serializer):
    rating = RatingField(min_value=1, max_value=5)
    feedback = TextField(max_length=2000)
