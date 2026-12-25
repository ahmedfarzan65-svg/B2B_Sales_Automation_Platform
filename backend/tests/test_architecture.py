"""NFR-MNT-01: modules talk through service interfaces. NFR-SEC-01: every tenant table has forced RLS."""
import ast
from pathlib import Path

import pytest
from django.apps import apps
from django.db import connection

APPS = Path(__file__).resolve().parent.parent / "apps"


def cross_module_model_imports():
    for file in APPS.rglob("*.py"):
        own = file.relative_to(APPS).parts[0]
        if {"migrations", "tests"} & set(file.parts):
            continue
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom) or node.level or not node.module:
                continue
            parts = node.module.split(".")
            if parts[0] == "apps" and len(parts) > 1 and parts[1] != own:
                names = [a.name for a in node.names]
                if parts[2:3] == ["models"] or (len(parts) == 2 and "models" in names):
                    yield f"{file.relative_to(APPS)}:{node.lineno} imports {node.module}"


def test_no_cross_module_model_imports():
    assert list(cross_module_model_imports()) == []


@pytest.mark.django_db
def test_every_tenant_table_forces_row_level_security():
    exempt = {"workspace_membership", "workspace_invitation", "feature_flag", "job_alert", "notification"}
    tables = {m._meta.db_table for m in apps.get_models()
              if any(f.name == "workspace" and f.is_relation for f in m._meta.local_fields)}
    with connection.cursor() as cur:
        cur.execute("SELECT relname FROM pg_class WHERE relrowsecurity AND relforcerowsecurity")
        protected = {row[0] for row in cur.fetchall()}
    missing = tables - protected - exempt
    assert not missing, f"tables without forced RLS: {sorted(missing)}"
