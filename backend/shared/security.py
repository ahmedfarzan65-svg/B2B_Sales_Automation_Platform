"""Row level security, same-workspace composite foreign keys and runtime grants.

Applied after every `migrate` (post_migrate) so new tables and columns are always covered. Idempotent.
"""
from django.db import transaction

# Identity and platform tables: authorised in application code (needed before a workspace is known).
RLS_EXEMPT = {
    "workspace_membership", "workspace_invitation",
    "feature_flag", "job_alert",
}
NULLABLE_SCOPE = {"audit_event", "suppression_entry", "outbox_event"}
APPEND_ONLY = ("audit_event", "usage_ledger_entry", "delivery_event", "suppression_decision")

CURRENT = "nullif(current_setting('app.workspace_id', true), '')::uuid"
PLATFORM = "current_setting('app.platform', true) = 'on'"


def tenant_models(apps):
    for model in apps.get_models():
        if any(f.name == "workspace" and f.is_relation for f in model._meta.local_fields):
            yield model


def apply_security(apps, connection):
    with transaction.atomic(), connection.cursor() as cursor:
        _apply(apps, cursor.execute)


def _apply(apps, run):
    models = list(tenant_models(apps))
    tables = {m._meta.db_table for m in models}
    for model in models:
        table = model._meta.db_table
        if table in RLS_EXEMPT:
            continue
        run(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        run(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        run(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"')
        if table in NULLABLE_SCOPE:
            run(f'CREATE POLICY tenant_isolation ON "{table}" '
                f'USING (workspace_id IS NULL OR workspace_id = {CURRENT}) '
                f'WITH CHECK (workspace_id = {CURRENT} OR (workspace_id IS NULL AND '
                f"({PLATFORM} OR '{table}' = 'audit_event')))")
        else:
            run(f'CREATE POLICY tenant_isolation ON "{table}" '
                f'USING (workspace_id = {CURRENT}) WITH CHECK (workspace_id = {CURRENT})')

    done_unique = set()
    for model in models:
        child = model._meta.db_table
        for field in model._meta.local_fields:
            if not field.is_relation or field.name == "workspace" or not field.db_constraint:
                continue
            parent = field.related_model._meta.db_table
            if parent not in tables:
                continue
            if parent not in done_unique:
                run(f'ALTER TABLE "{parent}" DROP CONSTRAINT IF EXISTS "{parent}_ws_id_uq" CASCADE')
                run(f'ALTER TABLE "{parent}" ADD CONSTRAINT "{parent}_ws_id_uq" UNIQUE (workspace_id, id)')
                done_unique.add(parent)
            name = f"fk_ws_{child}_{field.column}"[:63]
            run(f'ALTER TABLE "{child}" DROP CONSTRAINT IF EXISTS "{name}"')
            run(f'ALTER TABLE "{child}" ADD CONSTRAINT "{name}" FOREIGN KEY (workspace_id, "{field.column}") '
                f'REFERENCES "{parent}" (workspace_id, id) DEFERRABLE INITIALLY DEFERRED')

    run("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pf_app') THEN
            GRANT USAGE ON SCHEMA public TO pf_app;
            GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO pf_app;
            GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO pf_app;
            REVOKE INSERT, UPDATE, DELETE ON django_migrations FROM pf_app;
        END IF;
    END $$""")
    for table in APPEND_ONLY:
        run(f"""DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pf_app') THEN
                REVOKE UPDATE, DELETE ON "{table}" FROM pf_app;
            END IF;
        END $$""")
