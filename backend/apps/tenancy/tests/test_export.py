"""Workspace data export."""
import io
import json
import zipfile

import pytest

from apps.sending.tests import factory

pytestmark = pytest.mark.django_db


def test_export_has_the_workspace_data_and_no_secrets(owner, outsider, member, viewer):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        factory.mailbox(ws, owner.user)
        person = factory.contact(ws)
    with outsider.ctx():
        other = factory.contact(factory.ready_workspace(outsider.workspace), email="other@elsewhere.example")
    assert owner.post("api-keys", {"label": "k", "scopes": ["leads.read"]}).status_code == 201
    for actor in (member, viewer):
        assert actor.get("export").status_code == 403
    assert outsider.client.get(outsider.url("export", owner.workspace)).status_code == 404
    res = owner.get("export")
    assert res.status_code == 200 and res["Content-Type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(b"".join(res.streaming_content)))
    data = {n[:-5]: json.loads(archive.read(n)) for n in archive.namelist()}
    assert [c["email"] for c in data["contacts"]] == [person.email]
    assert other.email not in json.dumps(data)
    assert data["manifest"]["records"]["contacts"] == 1 and len(data["mailboxes"]) == 1
    keys = {k for table, records in data.items() if isinstance(records, list) for r in records for k in r}
    assert not [k for k in keys if any(w in k for w in ("secret", "token", "hash", "password", "encrypted",
                                                        "smtp_config"))]
    with owner.ctx():
        from apps.audit.models import AuditEvent
        assert AuditEvent.objects.filter(action="workspace.exported").exists()
