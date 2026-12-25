"""FR-DAT-01, FR-DAT-04, FR-DAT-05, FR-DAT-09, FR-ICP-06 and custom fields."""
import pytest
from django.core.management import call_command

from apps.companies import services

pytestmark = pytest.mark.django_db


def make(actor, **data):
    r = actor.post("companies", {"name": "Acme Corp", "domain": "acme.example", **data})
    assert r.status_code == 201, r.json()
    return r.json()["data"]


def test_create_upsert_by_domain_and_provenance(owner):
    c = make(owner, industry="Software", employee_count=50)
    again = owner.post("companies", {"name": "Acme", "website_url": "https://www.acme.example/about",
                                     "geography": "Germany"})
    assert again.status_code == 200 and again.json()["data"]["id"] == c["id"]
    detail = owner.get(f"companies/{c['id']}").json()["data"]
    assert detail["domain"] == "acme.example" and detail["geography"] == "Germany"
    assert {"name", "industry", "geography"} <= {p["field"] for p in detail["provenance"]}
    assert all(p["provider"] == "manual" and p["retrieved_at"] for p in detail["provenance"])


def test_low_confidence_source_does_not_overwrite(owner):
    make(owner, industry="Software")
    with owner.ctx():
        company, created = services.upsert(owner.workspace, {"domain": "acme.example", "industry": "Mining",
                                                             "geography": "Peru"},
                                           provider="apollo", confidence=0.5)
    assert not created and company.industry == "Software" and company.geography == "Peru"


def test_search_filters_and_pagination(owner):
    make(owner, industry="Software", employee_count=50, geography="Germany", description="payments api")
    make(owner, name="Beta", domain="beta.example", industry="Retail", employee_count=900, geography="Canada")
    names = lambda qs: [c["name"] for c in owner.client.get(owner.url("companies/search"), qs).json()["data"]]
    assert names({"industry": "soft"}) == ["Acme Corp"]
    assert names({"employee_min": 100}) == ["Beta"]
    assert names({"geography": "Germany,Canada", "ordering": "-employee_count"}) == ["Beta", "Acme Corp"]
    assert names({"keywords": "payments"}) == ["Acme Corp"]
    assert names({"negative_keywords": "payments"}) == ["Beta"]
    assert owner.client.get(owner.url("companies"), {"page_size": 1}).json()["meta"]["total"] == 2
    assert owner.client.get(owner.url("companies"), {"employee_min": "x"}).status_code == 400
    assert owner.get("companies/facets").json()["data"]["industries"] == ["Retail", "Software"]


def test_validation_update_delete(owner, member):
    assert owner.post("companies", {}).status_code == 400
    assert owner.post("companies", {"name": "x", "employee_count": -1}).status_code == 400
    c = make(owner, industry="Software")
    r = owner.patch(f"companies/{c['id']}", {"industry": "", "name": "Acme Two"})
    assert r.json()["data"]["industry"] == "" and r.json()["data"]["name"] == "Acme Two"
    assert member.delete(f"companies/{c['id']}").status_code == 403
    assert owner.delete(f"companies/{c['id']}").status_code == 204
    assert owner.get(f"companies/{c['id']}").status_code == 404


def test_roles_and_cross_tenant(owner, viewer, outsider):
    c = make(owner)
    assert viewer.get("companies").status_code == 200
    assert viewer.post("companies", {"name": "Nope"}).status_code == 403
    assert viewer.patch(f"companies/{c['id']}", {"name": "Nope"}).status_code == 403
    assert viewer.get("companies/export").status_code == 403
    for path in ("companies", f"companies/{c['id']}", "companies/export", "custom-fields"):
        assert outsider.client.get(owner.url(path)).status_code == 404
    assert outsider.get(f"companies/{c['id']}").status_code == 404
    assert outsider.patch(f"companies/{c['id']}", {"name": "Stolen"}).status_code == 404
    assert outsider.delete(f"companies/{c['id']}").status_code == 404
    assert outsider.get("companies").json()["data"] == []
    mine = outsider.post("companies", {"name": "Mine"}).json()["data"]
    assert outsider.post("companies/merge", {"primary_id": mine["id"], "duplicate_ids": [c["id"]]}
                         ).status_code == 400


def test_custom_fields(owner, member, outsider):
    assert member.post("custom-fields", {"entity_type": "company", "key": "tier", "label": "Tier"}
                       ).status_code == 403
    f = owner.post("custom-fields", {"entity_type": "company", "key": "tier", "label": "Tier",
                                     "field_type": "number"})
    assert f.status_code == 201
    c = make(owner, custom={"tier": "2"})
    assert c["attributes"]["custom"] == {"tier": 2}
    assert owner.patch(f"companies/{c['id']}", {"custom": {"tier": "abc"}}).status_code == 400
    assert owner.patch(f"companies/{c['id']}", {"custom": {"nope": 1}}).status_code == 400
    assert outsider.delete(f"custom-fields/{f.json()['data']['id']}").status_code == 404
    assert "tier" in owner.get("companies/export").content.decode().splitlines()[0]


def test_duplicates_merge_and_export_neutralises_formulas(owner):
    a = make(owner, name="Globex Industries Inc", domain="globex.example")
    b = make(owner, name="Globex Industries", domain="globex-group.example", geography="Peru")
    pairs = owner.get("companies/duplicates").json()["data"]
    assert {pairs[0]["a"]["id"], pairs[0]["b"]["id"]} == {a["id"], b["id"]}
    contact = owner.post("contacts", {"first_name": "A", "email": "a@globex-group.example",
                                      "company_id": b["id"]}).json()["data"]
    merged = owner.post("companies/merge", {"primary_id": a["id"], "duplicate_ids": [b["id"]]}).json()["data"]
    assert merged["geography"] == "Peru"
    assert owner.get(f"contacts/{contact['id']}").json()["data"]["company"]["id"] == a["id"]
    make(owner, name="=cmd()", domain="evil.example")
    assert "'=cmd()" in owner.get("companies/export").content.decode()


def test_seed_demo_command(owner):
    call_command("seed_demo", owner.user.email)
    call_command("seed_demo", owner.user.email)  # idempotent
    assert owner.get("companies").json()["meta"]["total"] == 10
    assert owner.get("leads").json()["meta"]["total"] == 20
    lists = owner.get("lists").json()["data"]
    assert lists[0]["lead_count"] == 20


def test_import_companies_endpoint_and_delete_removes_company_only_leads(owner):
    from django.core.files.uploadedfile import SimpleUploadedFile
    existing = make(owner)
    upload = SimpleUploadedFile("c.csv", b"Company,Website,Country\nAcme Corp,acme.example,Peru\nNew,new.example,\n,,x\n")
    r = owner.client.post(owner.url("companies/import"), {"file": upload}, format="multipart")
    assert r.status_code == 200, r.json()
    d = r.json()["data"]
    assert (d["created"], d["matched"], d["rejected_rows"]) == (1, 1, 1)
    assert owner.get(f"companies/{existing['id']}").json()["data"]["geography"] == "Peru"
    owner.post("leads", {"company_id": existing["id"]})
    owner.delete(f"companies/{existing['id']}")
    assert owner.get("leads").json()["meta"]["total"] == 0


def test_openapi_schema_builds(owner):
    r = owner.client.get("/api/v1/openapi.json", HTTP_ACCEPT="application/json")
    assert r.status_code == 200 and b"/enrichment/estimate" in r.content
