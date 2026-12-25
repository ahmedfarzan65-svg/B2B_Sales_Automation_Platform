"""Workspace data export helper. Fields are always listed explicitly, so a new column (which may be a
secret) is never exported by accident."""


def rows(model, ws, fields):
    return model.objects.filter(workspace_id=ws.id).order_by("created_at", "id").values(
        "id", "created_at", *fields.split())
