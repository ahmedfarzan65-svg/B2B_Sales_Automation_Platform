"""FR-DAT-01, FR-DAT-04, FR-DAT-05, FR-ENR-10 and the DSAR service contract."""
import pytest

from apps.contacts import services

pytestmark = pytest.mark.django_db


def make(actor, **data):
    r = actor.post("contacts", {"first_name": "Ada", "last_name": "Lovelace", "email": "Ada@Engines.example",
                                "job_title": "VP Sales", **data})
    assert r.status_code == 201, r.json()
    return r.json()["data"]


def test_create_links_company_and_dedupes_by_email(owner):
    c = make(owner)
    assert c["email"] == "ada@engines.example" and c["company"]["domain"] == "engines.example"
    assert c["quality_score"] > 0 and c["email_status"] == "unknown"
    again = owner.post("contacts", {"email": "ada@engines.example", "phone": "+1 202 555 0100"})
    assert again.status_code == 200 and again.json()["data"]["id"] == c["id"]
    detail = owner.get(f"contacts/{c['id']}").json()["data"]
    assert {"email", "phone"} <= {p["field"] for p in detail["provenance"]}


def test_free_mail_domain_is_not_a_company(owner):
    assert make(owner, email="ada@gmail.com")["company"] is None


def test_validation_and_merge_fields(owner):
    assert owner.post("contacts", {}).status_code == 400
    assert owner.post("contacts", {"email": "bad"}).status_code == 400
    assert owner.post("contacts", {"first_name": "x", "linkedin_url": "https://evil.example/x"}).status_code == 400
    c = make(owner, company_name="Engines")
    with owner.ctx():
        fields = services.merge_fields(services.get_by_email(owner.workspace, "ADA@engines.example"))
    assert set(fields) == {"first_name", "last_name", "full_name", "job_title", "email", "company_name",
                           "industry", "geography", "company_domain", "employee_count"}
    assert fields["company_name"] == "Engines" and c["id"]


def test_search_update_conflict_delete(owner, member):
    a = make(owner)
    b = make(owner, email="bob@engines.example", first_name="Bob", last_name="Babbage")
    assert [x["id"] for x in owner.client.get(owner.url("contacts"), {"q": "bob bab"}).json()["data"]] == [b["id"]]
    assert owner.patch(f"contacts/{b['id']}", {"email": a["email"]}).status_code == 409
    r = owner.patch(f"contacts/{b['id']}", {"job_title": "", "email": "robert@engines.example"})
    assert r.json()["data"]["job_title"] == "" and r.json()["data"]["email"] == "robert@engines.example"
    assert member.delete(f"contacts/{a['id']}").status_code == 403
    assert owner.delete(f"contacts/{a['id']}").status_code == 204


def test_merge_keeps_one_lead(owner):
    a = make(owner, job_title="")
    b = make(owner, email="ada2@engines.example", phone="+1 202 555 0101")
    for c in (a, b):
        assert owner.post("leads", {"contact_id": c["id"]}).status_code == 201
    pairs = owner.get("contacts/duplicates").json()["data"]
    assert len(pairs) == 1
    merged = owner.post("contacts/merge", {"primary_id": a["id"], "duplicate_ids": [b["id"]]}).json()["data"]
    assert merged["job_title"] == "VP Sales" and merged["phone"]
    assert owner.get("leads").json()["meta"]["total"] == 1


def test_roles_and_cross_tenant(owner, viewer, outsider):
    c = make(owner)
    assert viewer.get(f"contacts/{c['id']}").status_code == 200
    assert viewer.post("contacts", {"email": "z@z.example"}).status_code == 403
    for path in ("contacts", f"contacts/{c['id']}", f"contacts/{c['id']}/provenance"):
        assert outsider.client.get(owner.url(path)).status_code == 404
    assert outsider.get(f"contacts/{c['id']}").status_code == 404
    assert outsider.patch(f"contacts/{c['id']}", {"first_name": "x"}).status_code == 404
    with outsider.ctx():
        assert services.get(outsider.workspace, c["id"]) is None
        assert services.get_by_email(outsider.workspace, c["email"]) is None
    assert outsider.post("contacts", {"first_name": "x", "company_id": c["company"]["id"]}).status_code == 404


def test_export_and_erase(owner, outsider):
    c = make(owner)
    owner.post("leads", {"contact_id": c["id"]})
    with owner.ctx():
        data = services.export_data(owner.workspace, c["email"])
        assert data["contact"]["id"] == c["id"] and data["leads"] and data["provenance"]
    with outsider.ctx():
        assert services.erase(outsider.workspace, c["email"], outsider.user) == 0
    with owner.ctx():
        assert services.erase(owner.workspace, c["email"], owner.user) >= 2
        assert services.export_data(owner.workspace, c["email"])["contact"] is None
    assert owner.get("leads").json()["meta"]["total"] == 0
