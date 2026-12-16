from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("freelancing", "0002_project_is_moderated")]

    operations = [
        migrations.AddField(
            model_name="project",
            name="archived_from_status",
            field=models.CharField(
                blank=True,
                choices=[
                    ("DRAFT", "Draft"), ("OPEN", "Open"), ("IN_PROGRESS", "In progress"),
                    ("COMPLETED", "Completed"), ("CANCELLED", "Cancelled"), ("ARCHIVED", "Archived"),
                ],
                max_length=11,
                null=True,
            ),
        ),
    ]
