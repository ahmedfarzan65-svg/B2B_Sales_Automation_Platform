"""Workspace context for PostgreSQL row level security."""
from contextlib import contextmanager

from django.db import connection, transaction


def set_workspace(workspace_id):
    """Scope the current transaction to one workspace. Call only after authorising the caller."""
    with connection.cursor() as cur:
        cur.execute("SELECT set_config('app.workspace_id', %s, true)", [str(workspace_id or "")])


def current_workspace():
    with connection.cursor() as cur:
        cur.execute("SELECT current_setting('app.workspace_id', true)")
        return cur.fetchone()[0] or None


@contextmanager
def workspace_context(workspace_id):
    """For workers, commands and public token endpoints."""
    with transaction.atomic():
        previous = current_workspace()
        set_workspace(workspace_id)
        yield
        # On error the savepoint rollback reverts the setting; restore only on success.
        set_workspace(previous)


@contextmanager
def platform_context():
    """Allows writing platform-global rows (workspace_id IS NULL). Platform staff code only."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT set_config('app.platform', 'on', true)")
        yield
        with connection.cursor() as cur:
            cur.execute("SELECT set_config('app.platform', '', true)")
