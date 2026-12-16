from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("freelancing", "0003_project_archived_from_status"),
        ("moderation", "0002_audit_append_only"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="deleted_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.RunSQL(
            sql="""
                CREATE FUNCTION skillnest_protect_project_delete() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    IF OLD.deleted_at IS NOT NULL OR OLD.is_moderated
                        OR OLD.status IN ('IN_PROGRESS', 'COMPLETED')
                        OR OLD.archived_from_status IN ('IN_PROGRESS', 'COMPLETED')
                        OR EXISTS (
                            SELECT 1 FROM public.moderation_auditlog
                            WHERE target_kind = 'project' AND target_id = OLD.id
                        )
                    THEN
                        RAISE EXCEPTION 'SkillNest project history prevents permanent deletion'
                        USING ERRCODE = '23001', CONSTRAINT = 'skillnest_project_delete_guard';
                    END IF;
                    RETURN OLD;
                END;
                $$;
                CREATE TRIGGER skillnest_project_delete_guard
                BEFORE DELETE ON freelancing_project
                FOR EACH ROW EXECUTE FUNCTION skillnest_protect_project_delete();
            """,
            reverse_sql="""
                DROP TRIGGER skillnest_project_delete_guard ON freelancing_project;
                DROP FUNCTION skillnest_protect_project_delete();
            """,
        ),
    ]
