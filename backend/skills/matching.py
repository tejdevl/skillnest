from django.db.models import Count, F, Q, Value
from django.db.models.functions import NullIf


def profile_skill_ids(user):
    profile = getattr(user, "profile", None)
    return {skill.pk for skill in profile.skills.all()} if profile else set()


def skill_match(listing, member_skill_ids):
    matched, missing = [], []
    for skill in listing.required_skills.all():
        group = matched if skill.pk in member_skill_ids else missing
        group.append({"id": skill.pk, "name": skill.name})
    total = len(matched) + len(missing)
    return {
        "match_percentage": round(100 * len(matched) / total, 2) if total else None,
        "matched_skills": matched,
        "missing_skills": missing,
    }


def rank_by_skill_match(queryset, member_skill_ids, published_field):
    # Use the same snapshot of skill IDs for ranking and for the page's displayed matches.
    matched_count = (
        Count("required_skills", distinct=True, filter=Q(required_skills__in=member_skill_ids))
        if member_skill_ids else Value(0)
    )
    return queryset.annotate(
        required_count=Count("required_skills", distinct=True),
        matched_count=matched_count,
    ).alias(
        match_score=100.0 * F("matched_count") / NullIf(F("required_count"), 0),
    ).order_by(
        F("match_score").desc(nulls_last=True), F(published_field).desc(nulls_last=True), "-pk",
    )
