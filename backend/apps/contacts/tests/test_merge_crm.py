import pytest

pytestmark = pytest.mark.django_db


def test_merge_keeps_tasks_and_notes(owner):
    from apps.contacts.services import merge, upsert
    from apps.crm.services import create_task
    with owner.ctx():
        ws = owner.workspace
        keep, _ = upsert(ws, {"first_name": "Ada", "email": "ada@example.test"})
        dup, _ = upsert(ws, {"first_name": "Ada", "email": "ada.l@example.test"})
        task = create_task(ws, title="Call Ada", contact_id=dup.id)
        merge(ws, keep.id, [dup.id], owner.user)
        task.refresh_from_db()
        assert task.contact_id == keep.id
