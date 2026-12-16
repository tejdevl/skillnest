from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Review(models.Model):
    contract = models.ForeignKey("freelancing.Contract", on_delete=models.PROTECT, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="written_reviews")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="received_reviews")
    rating = models.PositiveSmallIntegerField()
    feedback = models.TextField(max_length=2000)
    is_moderated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["recipient", "-created_at", "-id"], condition=Q(is_moderated=False),
                         name="review_public_recipient"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["contract", "reviewer"], name="review_one_per_participant"),
            models.CheckConstraint(condition=~Q(reviewer=F("recipient")), name="review_no_self"),
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5"),
        ]
