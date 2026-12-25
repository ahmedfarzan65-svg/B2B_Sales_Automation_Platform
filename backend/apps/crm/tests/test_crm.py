"""FR-CRM-01..10, FR-CHN-08."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.crm import scoring, services

from .helpers import make_company, make_contact

def make_deal(actor, **extra):
    company = make_company(actor)
    contact = make_contact(actor, company)
    res = actor.post("deals", {"company_id": str(company.id), "name": "Renewal", "value": "1000.00",
                               "contact_ids": [str(contact.id)], **extra})
    assert res.status_code == 201, res.json()
    return res.json()["data"], company, contact


def stages(actor):
    return actor.get("pipelines").json()["data"][0]["stages"]


def test_default_pipeline_lazy_and_single(owner):
    assert len(stages(owner)) == 7
    assert len(owner.get("pipelines").json()["data"]) == 1


def test_stage_crud_and_reorder(owner):
    first = owner.get("pipelines").json()["data"][0]
    new = owner.post(f"pipelines/{first['id']}/stages", {"name": "Trial", "probability": 70}).json()["data"]
    ids = [s["id"] for s in stages(owner)]
    ids.insert(2, ids.pop(ids.index(new["id"])))
    res = owner.post(f"pipelines/{first['id']}/reorder", {"stage_ids": ids})
    assert [s["id"] for s in res.json()["data"]["stages"]] == ids
    assert owner.post(f"pipelines/{first['id']}/reorder", {"stage_ids": ids[:2]}).status_code == 400
    assert owner.delete(f"stages/{new['id']}").status_code == 204


def test_deal_needs_contact_and_moves_with_reason(owner):
    company = make_company(owner, "NoContact")
    assert owner.post("deals", {"company_id": str(company.id), "name": "x", "contact_ids": []}).status_code == 400
    deal, company, contact = make_deal(owner)
    target = stages(owner)[2]
    res = owner.patch(f"deals/{deal['id']}/stage", {"stage_id": target["id"], "reason": "Demo booked"})
    assert res.json()["data"]["stage"]["id"] == target["id"]
    stale = owner.patch(f"deals/{deal['id']}/stage",
                        {"stage_id": stages(owner)[3]["id"], "expected_stage_id": deal["stage"]["id"]})
    assert stale.status_code == 409
    log = owner.get(f"timeline/company/{company.id}").json()["data"]
    assert log[0]["payload"]["reason"] == "Demo booked" and log[0]["payload"]["source"] == "manual"
    with owner.ctx():
        from shared.models import OutboxEvent
        assert OutboxEvent.objects.filter(event_type="deal.stage_changed").count() == 1
    assert owner.delete(f"stages/{target['id']}").status_code == 422


def test_forecast_and_filters(owner, member):
    deal, *_ = make_deal(owner, close_date="2027-03-01")
    data = owner.get("forecast").json()["data"]
    assert data["open_value"] == 1000.0 and data["weighted_value"] == 100.0
    assert owner.get("deals", owner_id=str(owner.user.id)).json()["meta"]["total"] == 1
    assert owner.get("deals", owner_id=str(member.user.id)).json()["meta"]["total"] == 0
    assert owner.get("deals", close_from="2027-04-01").json()["meta"]["total"] == 0
    assert owner.get("deals", stage_id="nonsense").status_code == 400
    assert owner.patch(f"deals/{deal['id']}", {"value": "50"}).json()["data"]["value"] == "50.00"


def test_tasks_notes_and_contact_timeline_reaches_company(owner):
    deal, company, contact = make_deal(owner)
    assert owner.post("tasks", {"title": "no date"}).status_code == 400
    due = (timezone.now() - timedelta(days=1)).isoformat()
    task = owner.post("tasks", {"title": "Call Pat", "kind": "call", "due_at": due,
                                "contact_id": str(contact.id)}).json()["data"]
    assert task["assignee"]["id"] == str(owner.user.id)
    assert owner.get("tasks", due="overdue", assignee="me").json()["meta"]["total"] == 1
    assert owner.post(f"tasks/{task['id']}/complete", {"note": "Left voicemail"}).json()["data"]["status"] == "done"
    assert owner.post(f"tasks/{task['id']}/complete").status_code == 409
    owner.post("notes", {"entity_type": "contact", "entity_id": str(contact.id), "body": "Prefers mornings"})
    summaries = [a["summary"] for a in owner.get(f"timeline/company/{company.id}").json()["data"]]
    assert any("voicemail" in str(a) or "Call task completed" in a for a in summaries)
    assert any("Prefers mornings" in a for a in summaries)
    assert owner.get("notes", entity_type="contact", entity_id=str(contact.id)).json()["meta"]["total"] == 1


def test_cross_tenant_and_roles(owner, outsider, viewer, member):
    deal, company, contact = make_deal(owner)
    assert outsider.client.get(outsider.url(f"deals/{deal['id']}", owner.workspace)).status_code == 404
    assert outsider.get(f"deals/{deal['id']}").status_code == 404
    bad = outsider.post("deals", {"company_id": str(company.id), "name": "steal",
                                  "contact_ids": [str(contact.id)]})
    assert bad.status_code == 400
    assert outsider.get(f"timeline/company/{company.id}").status_code == 400
    assert outsider.post("tasks", {"title": "x", "due_at": timezone.now().isoformat(),
                                   "assignee_id": str(owner.user.id)}).status_code == 400
    assert viewer.get("deals").status_code == 200
    assert viewer.post("tasks", {"title": "x", "due_at": timezone.now().isoformat()}).status_code == 403
    note = owner.post("notes", {"entity_type": "deal", "entity_id": deal["id"], "body": "mine"}).json()["data"]
    assert member.delete(f"notes/{note['id']}").status_code == 403


def test_scoring_baselines():
    rows = [{"id": i, "score": i, "fit_score": 50, "engagement_score": i, "created_at": -i,
             "status": "replied" if i >= 25 else "new"} for i in range(30)]
    result = scoring.evaluate(rows, k=5)
    by = {m["method"]: m for m in result["methods"]}
    assert by["combined"]["precision_at_k"] == 1 and by["combined"]["auc"] == 1
    assert by["fit_only"]["auc"] == 0.5 and by["recency"]["auc"] == 0
    assert result["enough_data"]
    assert scoring.evaluate([])["leads"] == 0


def test_lead_scoring_endpoint_and_summary_contract(owner):
    assert owner.get("lead-scoring").json()["data"]["leads"] == 0
    with owner.ctx():
        rows = services.pipeline_summary(owner.workspace)
    assert {"stage_id", "name", "count", "value", "weighted"} <= set(rows[0])


def test_erasing_a_contact_removes_their_timeline_and_notes(owner):
    deal, company, contact = make_deal(owner)
    owner.post("notes", {"entity_type": "contact", "entity_id": str(contact.id), "body": "private detail"})
    with owner.ctx():
        from apps.crm.models import Activity, Note
        contact.delete()
        assert not Note.objects.exists()
        assert not Activity.objects.filter(summary__contains="private detail").exists()


def test_positive_reply_raises_the_lead_score(owner):
    from apps.leads import services as leads
    from shared.outbox import dispatch_pending, emit
    from apps.crm import handlers  # noqa: F401  (registers the handlers)
    contact = make_contact(owner, make_company(owner))
    with owner.ctx():
        lead, _ = leads.create(owner.workspace, contact=contact)
        for label in ("meeting_request", "out_of_office"):
            emit(owner.workspace.id, "email.replied", lead,
                 {"contact_id": str(contact.id), "label": label, "thread_id": str(lead.id)})
        dispatch_pending(owner.workspace.id)
        assert leads.get(owner.workspace, lead.id).engagement_score == 40


def test_merge_contact_moves_crm_records_before_delete(owner):
    deal, company, contact = make_deal(owner)
    keep = make_contact(owner, company, email="keep@acme.test")
    owner.post("notes", {"entity_type": "contact", "entity_id": str(contact.id), "body": "carry me"})
    with owner.ctx():
        services.merge_contact(owner.workspace, contact.id, keep.id)
        contact.delete()
        assert services.filter_deals(owner.workspace, {"contact_id": keep.id}).count() == 1
        assert services.notes(owner.workspace, "contact", keep.id).count() == 1


def test_automated_tasks_still_get_an_owner_and_due_date(owner):
    """FR-CRM-04."""
    from apps.crm import services

    with owner.ctx():
        task = services.create_task(owner.workspace, title="Follow up")
        assert task.assignee_id == owner.user.id
        assert task.due_at is not None
