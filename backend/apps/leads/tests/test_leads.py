"""FR-DAT-02, FR-DAT-03, FR-DAT-04, FR-DAT-07, FR-DAT-08, FR-DAT-09, FR-CRM-08."""
import io
import json
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from openpyxl import Workbook

from apps.leads import services
from apps.leads.models import ImportPreview, Lead
from shared import outbox

pytestmark = pytest.mark.django_db

CSV = ("Company,Email,First Name,Last Name,Employees,Tags\n"
       "Acme,ann@acme.example,Ann,Lee,50,hot\n"
       "Acme,not-an-email,Bad,Row,50,\n"
       "Beta,bo@beta.example,Bo,Ray,many,\n"
       "Acme,ANN@acme.example,Ann,,,\n"
       "Gamma,gus@gamma.example,Gus,Orr,10,cold\n")


def preview(actor, content=CSV, name="leads.csv", mapping=None):
    payload = {"file": SimpleUploadedFile(name, content if isinstance(content, bytes) else content.encode())}
    if mapping:
        payload["mapping"] = json.dumps(mapping)
    return actor.client.post(actor.url("leads/import/preview"), payload, format="multipart")


def commit(actor, preview_id, **extra):
    return actor.post("leads/import/commit", {"preview_id": preview_id, **extra})


def test_preview_persists_nothing_and_reports_rows(owner):
    r = preview(owner)
    assert r.status_code == 200, r.json()
    d = r.json()["data"]
    assert (d["total_rows"], d["valid_rows"], d["rejected_rows"], d["duplicate_rows"]) == (5, 2, 2, 1)
    assert {(e["row"], e["field"]) for e in d["errors"]} == {(3, "email"), (4, "employee_count")}
    assert d["mapping"]["Email"] == "email" and d["mapping"]["Company"] == "company_name"
    assert owner.get("leads").json()["meta"]["total"] == 0
    assert owner.get("contacts").json()["meta"]["total"] == 0


def test_commit_creates_and_is_idempotent(owner):
    pid = preview(owner).json()["data"]["preview_id"]
    r = commit(owner, pid, list_name="Imported", tags=["q1"], purchased=True)
    assert r.status_code == 200, r.json()
    d = r.json()["data"]
    assert (d["created_leads"], d["created_contacts"], d["created_companies"]) == (2, 2, 2)
    assert commit(owner, pid).json()["data"] == d
    assert owner.get("leads").json()["meta"]["total"] == 2
    lst = owner.get("lists").json()["data"][0]
    assert lst["lead_count"] == 2 and lst["flagged_purchased"]
    lead = owner.client.get(owner.url("leads"), {"q": "ann"}).json()["data"][0]
    assert lead["tags"] == ["hot", "q1"] and lead["source"] == "import"
    assert lead["company"]["employee_count"] == 50
    with owner.ctx():
        assert ImportPreview.objects.get(id=pid).valid_rows == []


@pytest.mark.parametrize("mode,title,conflicts", [("skip", "CTO", 0), ("merge_review", "CTO", 1),
                                                  ("overwrite", "CEO", 0)])
def test_dedupe_modes(owner, mode, title, conflicts):
    owner.post("contacts", {"email": "ann@acme.example", "job_title": "CTO"})
    d = preview(owner, "Email,Title,Phone\nann@acme.example,CEO,+1 202 555 0100\n").json()["data"]
    assert d["duplicate_rows"] == 1 and d["sample"][0]["existing"]
    result = commit(owner, d["preview_id"], dedupe_mode=mode).json()["data"]
    assert len(result["conflicts"]) == conflicts and result["created_contacts"] == 0
    contact = owner.get("contacts").json()["data"][0]
    assert contact["job_title"] == title
    assert bool(contact["phone"]) is (mode != "skip")


def test_xlsx_and_custom_mapping(owner):
    owner.post("custom-fields", {"entity_type": "contact", "key": "seg", "label": "Segment"})
    book = Workbook()
    book.active.append(["Mail", "Company", "Segment"])
    book.active.append(["zed@zeta.example", "Zeta", "gold"])
    buffer = io.BytesIO()
    book.save(buffer)
    r = preview(owner, buffer.getvalue(), "x.xlsx",
                {"Mail": "email", "Company": "company_name", "Segment": "custom.seg"})
    assert r.json()["data"]["valid_rows"] == 1, r.json()
    commit(owner, r.json()["data"]["preview_id"])
    assert owner.get("contacts").json()["data"][0]["attributes"]["custom"] == {"seg": "gold"}


def test_bad_uploads(owner):
    assert preview(owner, b"\x00\x01binary").status_code == 400
    assert preview(owner, b"not a zip", "a.xlsx").status_code == 400
    assert preview(owner, "", "a.csv").status_code == 400
    assert preview(owner, "a,b\n1,2", "a.exe").status_code == 400
    assert preview(owner, CSV, mapping={"Email": "password"}).status_code == 400
    assert preview(owner, CSV, mapping={"Nope": "email"}).status_code == 400
    assert owner.post("leads/import/preview").status_code == 400


def test_commit_rechecks_freshness_owner_and_tenant(owner, member, outsider, viewer):
    pid = preview(owner).json()["data"]["preview_id"]
    assert preview(viewer).status_code == 403
    assert commit(viewer, pid).status_code == 403
    assert commit(outsider, pid).status_code == 404
    assert commit(member, pid).status_code == 404  # another user's upload
    with owner.ctx():
        ImportPreview.objects.filter(id=pid).update(expires_at=timezone.now() - timedelta(seconds=1))
    assert commit(owner, pid).status_code == 422


def test_large_import_uses_bulk_queries(owner, django_assert_max_num_queries):
    rows = "".join(f"Co{i % 50},p{i}@co{i % 50}.example,P,Q{i}\n" for i in range(600))
    pid = preview(owner, "Company,Email,First Name,Last Name\n" + rows).json()["data"]["preview_id"]
    with django_assert_max_num_queries(80):
        r = commit(owner, pid)
    assert r.json()["data"]["created_leads"] == 600


def test_create_status_score_and_bulk(owner, member, viewer):
    lead = owner.post("leads", {"contact": {"email": "a@acme.example", "first_name": "A"}}).json()["data"]
    assert lead["status"] == "new" and lead["company"]["domain"] == "acme.example"
    assert owner.post("leads", {"contact_id": lead["contact"]["id"]}).status_code == 200
    assert owner.patch(f"leads/{lead['id']}", {"status": "contacted", "tags": ["vip"],
                                               "owner_id": str(member.user.id)}).status_code == 200
    with owner.ctx():
        services.add_engagement(owner.workspace, lead["contact"]["id"], 50)
        assert float(services.for_contact(owner.workspace, lead["contact"]["id"]).score) == 15.0
        assert services.status_counts(owner.workspace)["contacted"] == 1
        assert len(services.get_many(owner.workspace, [lead["id"]])) == 1
    assert viewer.post("leads/bulk", {"ids": [lead["id"]], "action": "tag", "tags": ["x"]}).status_code == 403
    assert member.post("leads/bulk", {"ids": [lead["id"]], "action": "delete"}).status_code == 403
    bulk = lambda **kw: member.post("leads/bulk", {"ids": [lead["id"]], **kw}).json()["data"]
    assert bulk(action="tag", tags=["x"])["affected"] == 1
    assert bulk(action="status", status="won")["affected"] == 1
    assert owner.get("leads/status-counts").json()["data"]["won"] == 1
    assert "a@acme.example" in owner.get("leads/export").content.decode()
    assert owner.post("leads/bulk", {"ids": [lead["id"]], "action": "delete"}).json()["data"]["affected"] == 1


def test_suppression_marks_lead_and_blocks_revival(owner):
    from apps.compliance.services import suppress
    import apps.leads.handlers  # noqa: F401
    lead = owner.post("leads", {"contact": {"email": "s@acme.example"}}).json()["data"]
    with owner.ctx():
        suppress(owner.workspace, "s@acme.example", "unsubscribe")
        outbox.dispatch_pending(owner.workspace.id)
    assert owner.get(f"leads/{lead['id']}").json()["data"]["status"] == "suppressed"
    assert owner.patch(f"leads/{lead['id']}", {"status": "new"}).status_code == 422


def test_merge_and_cross_tenant(owner, outsider):
    a = owner.post("leads", {"company": {"name": "A"}}).json()["data"]
    b = owner.post("leads", {"contact": {"email": "b@b.example"}}).json()["data"]
    for call in (lambda: outsider.get(f"leads/{a['id']}"),
                 lambda: outsider.patch(f"leads/{a['id']}", {"status": "won"}),
                 lambda: outsider.delete(f"leads/{a['id']}"),
                 lambda: outsider.post("leads", {"contact_id": b["contact"]["id"]})):
        assert call().status_code == 404
    assert outsider.post("leads/bulk", {"ids": [a["id"]], "action": "delete"}).json()["data"]["affected"] == 0
    with outsider.ctx():
        assert Lead.objects.count() == 0
    merged = owner.post("leads/merge", {"primary_id": a["id"], "duplicate_ids": [b["id"]]})
    assert merged.status_code == 200 and merged.json()["data"]["contact"]["email"] == "b@b.example"
    assert owner.get("leads").json()["meta"]["total"] == 1


def test_non_finite_filters_are_rejected(owner):
    for value in ("NaN", "Infinity", "abc"):
        assert owner.client.get(owner.url("leads"), {"min_score": value}).status_code == 400, value
