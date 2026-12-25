"""Row level security, same-workspace composite foreign keys, runtime grants and seed plans.

Runs after every app's schema so it can discover tenant tables from the model registry.
Idempotent: a later migration can call `apply_security` again after adding tables.
"""
from django.db import migrations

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


def apply_security(apps, schema_editor):
    run = schema_editor.execute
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


PLANS = [
    ("free", "Free", 0, {"emails": 1500, "enrichment_usd": 10, "ai_tokens": 200000, "mailboxes": 2, "members": 5}),
    ("growth", "Growth", 79, {"emails": 30000, "enrichment_usd": 150, "ai_tokens": 3000000, "mailboxes": 10,
                              "members": 25}),
    ("scale", "Scale", 249, {"emails": 3000000, "enrichment_usd": 1000, "ai_tokens": 20000000, "mailboxes": 500,
                             "members": 200}),
]


def seed_plans(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code, name, price, ent in PLANS:
        Plan.objects.update_or_create(code=code, defaults={"name": name, "price_monthly": price,
                                                           "entitlements": ent})


def leaf_dependencies():
    from pathlib import Path
    apps_dir = Path(__file__).resolve().parents[2] / "apps"
    deps = [("shared", "0001_initial")]
    for app in sorted(apps_dir.iterdir()):
        files = sorted(p.stem for p in (app / "migrations").glob("0*.py")) if app.is_dir() else []
        if files:
            deps.append((app.name, files[-1]))
    return deps


class Migration(migrations.Migration):
    dependencies = leaf_dependencies()
    operations = [
        migrations.RunPython(apply_security, migrations.RunPython.noop),
        migrations.RunPython(seed_plans, migrations.RunPython.noop),
    ]
