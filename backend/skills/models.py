from django.db import models
from django.db.models.functions import Lower


class Skill(models.Model):
    name = models.CharField(max_length=60)
    key = models.CharField(max_length=180, unique=True, editable=False)

    class Meta:
        ordering = [Lower("name"), "pk"]
        verbose_name_plural = "skills"

    def save(self, *args, **kwargs):
        self.name = self.normalize_name(self.name)
        self.key = self.name.casefold()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @staticmethod
    def normalize_name(value):
        return " ".join(value.split())

    @classmethod
    def resolve_names(cls, values):
        names = {}
        for value in values:
            name = cls.normalize_name(value)
            names.setdefault(name.casefold(), name)
        # Concurrent writes acquire unique keys in the same order.
        return [cls.objects.get_or_create(key=key, defaults={"name": names[key]})[0] for key in sorted(names)]
