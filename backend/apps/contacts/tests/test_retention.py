from datetime import timedelta

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db


def test_retention_purges_stale_contacts_but_keeps_recent(owner):
    from apps.compliance.privacy import apply_retention
    from apps.contacts.models import Contact
    from apps.contacts.services import upsert
    with owner.ctx():
        ws = owner.workspace
        old, _ = upsert(ws, {"first_name": "Old", "email": "old@example.test"})
        new, _ = upsert(ws, {"first_name": "New", "email": "new@example.test"})
        Contact.objects.filter(id=old.id).update(updated_at=timezone.now() - timedelta(days=ws.retention_days + 1))
        apply_retention(ws)
        assert list(Contact.objects.values_list("id", flat=True)) == [new.id]
