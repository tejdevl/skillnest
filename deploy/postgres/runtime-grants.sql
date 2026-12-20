-- As the migration role, after every schema release or logical restore.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM skillnest_runtime;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM skillnest_runtime;

GRANT SELECT ON
    django_content_type, django_migrations, auth_permission
TO skillnest_runtime;

GRANT SELECT, INSERT ON
    django_admin_log, token_blacklist_blacklistedtoken, messaging_message, moderation_auditlog
TO skillnest_runtime;

GRANT SELECT, INSERT, UPDATE ON
    accounts_user, accounts_userprofile, applications_application, jobs_job,
    freelancing_project, freelancing_proposal, freelancing_contract, freelancing_worksubmission,
    messaging_conversation, messaging_readstate, notifications_notification,
    reviews_review, moderation_report, moderation_announcement, token_blacklist_outstandingtoken, skills_skill
TO skillnest_runtime;

GRANT SELECT, INSERT, DELETE ON
    accounts_user_groups, accounts_user_user_permissions, accounts_userprofile_skills,
    jobs_job_required_skills, jobs_savedjob, freelancing_project_required_skills, freelancing_savedproject
TO skillnest_runtime;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    django_session, auth_group, auth_group_permissions, companies_company
TO skillnest_runtime;

GRANT DELETE ON accounts_user, accounts_userprofile, jobs_job, freelancing_project TO skillnest_runtime;

DO $$
DECLARE
    identity_sequence regclass;
BEGIN
    FOR identity_sequence IN
        SELECT seq.oid::regclass
        FROM pg_class AS seq
        JOIN pg_depend AS dep ON dep.objid = seq.oid AND dep.classid = 'pg_class'::regclass
                             AND dep.refclassid = 'pg_class'::regclass AND dep.deptype IN ('a', 'i')
        WHERE seq.relkind = 'S' AND seq.relnamespace = 'public'::regnamespace
          AND has_table_privilege('skillnest_runtime', dep.refobjid, 'INSERT')
    LOOP
        EXECUTE format('GRANT USAGE ON SEQUENCE %s TO skillnest_runtime', identity_sequence);
    END LOOP;
END $$;
