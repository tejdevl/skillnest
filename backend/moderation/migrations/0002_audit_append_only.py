from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("moderation", "0001_initial")]

    operations = [
        migrations.RunSQL(
            sql="""
                CREATE FUNCTION skillnest_reject_audit_mutation() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'SkillNest audit records are append-only' USING ERRCODE = '55000';
                END;
                $$;
                CREATE TRIGGER skillnest_audit_append_only
                BEFORE UPDATE OR DELETE ON moderation_auditlog
                FOR EACH ROW EXECUTE FUNCTION skillnest_reject_audit_mutation();
            """,
            reverse_sql="""
                DROP TRIGGER skillnest_audit_append_only ON moderation_auditlog;
                DROP FUNCTION skillnest_reject_audit_mutation();
            """,
        ),
    ]
