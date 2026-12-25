"""FR-DAT-06, FR-DAT-08, FR-DAT-09."""
import pytest

from apps.lists import services

pytestmark = pytest.mark.django_db


def lead(actor, email, industry="Software"):
    r = actor.post("leads", {"company": {"name": email.split("@")[1], "industry": industry},
                             "contact": {"email": email}})
    assert r.status_code == 201, r.json()
    return r.json()["data"]["id"]


def test_static_and_dynamic_lists(owner):
    a, b = lead(owner, "a@one.example"), lead(owner, "b@two.example", "Retail")
    static = owner.post("lists", {"name": "Hand picked", "lead_ids": [a]}).json()["data"]
    dynamic = owner.post("lists", {"name": "Retail", "list_type": "dynamic",
                                   "filter_definition": {"industry": "retail"}}).json()["data"]
    assert static["lead_count"] == 1 and dynamic["lead_count"] == 1
    assert [x["id"] for x in owner.get(f"lists/{dynamic['id']}/leads").json()["data"]] == [b]
    assert owner.post(f"lists/{static['id']}/items", {"lead_ids": [a, b]}).json()["data"]["added"] == 1
    assert owner.delete(f"lists/{static['id']}/items", {"lead_ids": [a]}).json()["data"]["removed"] == 1
    assert owner.post(f"lists/{dynamic['id']}/items", {"lead_ids": [a]}).status_code == 422
    with owner.ctx():
        obj = services.get(owner.workspace, dynamic["id"])
        assert [str(i) for i in services.lead_ids(owner.workspace, obj)] == [b]
    lead(owner, "c@three.example", "Retail")  # dynamic lists follow the data
    assert owner.get(f"lists/{dynamic['id']}").json()["data"]["lead_count"] == 2


def test_validation_bulk_move_and_export(owner):
    a = lead(owner, "a@one.example")
    first = owner.post("lists", {"name": "First", "lead_ids": [a]}).json()["data"]
    second = owner.post("lists", {"name": "Second"}).json()["data"]
    assert owner.post("lists", {"name": "First"}).status_code == 409
    assert owner.post("lists", {"name": "X", "list_type": "dynamic",
                                "filter_definition": {"password": 1}}).status_code == 400
    r = owner.post(f"lists/{first['id']}/bulk-actions", {"action": "move_to_list", "list_id": second["id"]})
    assert r.json()["data"]["affected"] == 1
    assert owner.get(f"lists/{first['id']}").json()["data"]["lead_count"] == 0
    assert owner.get(f"lists/{second['id']}").json()["data"]["lead_count"] == 1
    owner.post(f"lists/{second['id']}/bulk-actions", {"action": "tag", "tags": ["t"]})
    assert "a@one.example" in owner.get(f"lists/{second['id']}/export").content.decode()
    assert owner.patch(f"lists/{second['id']}", {"name": "Renamed"}).json()["data"]["name"] == "Renamed"
    assert owner.delete(f"lists/{second['id']}").status_code == 204


def test_roles_and_cross_tenant(owner, viewer, outsider):
    a = lead(owner, "a@one.example")
    lst = owner.post("lists", {"name": "Mine", "lead_ids": [a]}).json()["data"]
    assert viewer.get("lists").status_code == 200
    assert viewer.post("lists", {"name": "No"}).status_code == 403
    assert viewer.delete(f"lists/{lst['id']}").status_code == 403
    for suffix in ("", "/leads", "/export"):
        assert outsider.get(f"lists/{lst['id']}{suffix}").status_code == 404
    assert outsider.delete(f"lists/{lst['id']}").status_code == 404
    theirs = outsider.post("lists", {"name": "Theirs"}).json()["data"]
    assert outsider.post(f"lists/{theirs['id']}/items", {"lead_ids": [a]}).json()["data"]["added"] == 0
