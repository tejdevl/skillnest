"""Verify Django's runtime database identity on the disposable deployment."""

from django.db import connection

from moderation.models import AuditLog


with connection.cursor() as cursor:
    cursor.execute("""
        SELECT current_user,
               has_schema_privilege(current_user, 'public', 'CREATE'),
               has_table_privilege(current_user, 'moderation_auditlog', 'SELECT'),
               has_table_privilege(current_user, 'moderation_auditlog', 'INSERT'),
               has_table_privilege(current_user, 'moderation_auditlog', 'UPDATE'),
               has_table_privilege(current_user, 'moderation_auditlog', 'DELETE'),
               has_table_privilege(current_user, 'moderation_auditlog', 'TRUNCATE'),
               has_table_privilege(current_user, 'accounts_user', 'DELETE'),
               has_table_privilege(current_user, 'freelancing_project', 'DELETE'),
               has_table_privilege(current_user, 'freelancing_proposal', 'DELETE'),
               has_table_privilege(current_user, 'freelancing_contract', 'DELETE'),
               has_table_privilege(current_user, 'freelancing_worksubmission', 'DELETE'),
               has_table_privilege(current_user, 'moderation_report', 'DELETE')
    """)
    assert cursor.fetchone() == (
        "skillnest_runtime", False, True, True, False, False, False, False, True, False, False, False, False,
    )
    cursor.execute("SELECT tgname FROM pg_trigger WHERE tgrelid = 'moderation_auditlog'::regclass AND NOT tgisinternal")
    assert cursor.fetchone()[0] == "skillnest_audit_append_only"
assert AuditLog.objects.exists()
print("Runtime role, project deletion grants, and audit trigger verified.")
