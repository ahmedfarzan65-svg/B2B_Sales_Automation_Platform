"""FR-SEQ-01..11, FR-SND-07/08, FR-CHN-04/05, FR-MBX-09."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.campaigns import content, graph as graphs, services
from apps.campaigns.models import CampaignEnrollment
from apps.sending import services as sending
from apps.sending.models import SendJob
from apps.sending.tests import factory

pytestmark = pytest.mark.django_db


def test_merge_spintax_and_unfilled_fields():
    fields = {"first_name": "Ana", "company_name": ""}
    assert content.render("Hi {{first_name}} at {{company_name|your team}}", fields) == "Hi Ana at your team"
    assert content.render("{{company_name}}", fields) == "{{company_name}}"
    assert content.render("{{password|x}}", fields) == "{{password|x}}"
    text = "{Hi|Hello} {{first_name}}"
    assert content.render(text, fields, "s1") == content.render(text, fields, "s1")
    assert content.render(text, fields, "s1").split()[0] in ("Hi", "Hello")
    assert content.render("{{first_name}}", {"first_name": "{{evil}}"}) == "evil"
    assert content.unfilled("Hi {{ }}", "{{first_name}}") == ["first_name", "malformed_field"]


def test_spam_score():
    good = content.spam_score("Quick question", "Hi Ana, I noticed your team is hiring. Is pipeline a focus this year?")
    bad = content.spam_score("FREE MONEY ACT NOW!!!", "Click here, guaranteed winner!!! Buy now 100% free $$$")
    assert good[0] < 15 and bad[0] > 60 and bad[1]


def node(i, kind, **data):
    return {"id": i, "type": kind, "data": data}


def edge(a, b, branch=None):
    return {"source": a, "target": b, "branch": branch}


@pytest.mark.parametrize("graph,expected", [
    (graphs.from_steps(factory.STEPS), None),
    (graphs.from_steps([]), "at least one"),
    ({"nodes": [node("start", "start"), node("a", "email", body="x"), node("b", "wait", days=1)],
      "edges": [edge("start", "a"), edge("a", "b"), edge("b", "a")]}, "loops back"),
    ({"nodes": [node("start", "start"), node("a", "email", body="x"), node("end", "end"),
                node("z", "call_task", title="t")],
      "edges": [edge("start", "a"), edge("a", "end"), edge("z", "end")]}, "cannot be reached"),
    ({"nodes": [node("start", "start"), node("a", "email", body="x")], "edges": [edge("start", "a")]}, "no exit"),
    ({"nodes": [node("start", "start"), node("a", "email", body="x"), node("c", "condition", on="reply"),
                node("end", "end")],
      "edges": [edge("start", "a"), edge("a", "c"), edge("c", "end", "yes")]}, "one yes and one no"),
    ({"nodes": [node("start", "start"), node("a", "email", body="{{ssn}}"), node("end", "end")],
      "edges": [edge("start", "a"), edge("a", "end")]}, "unknown merge"),
    ({"nodes": [node("start", "start")], "edges": [edge("start", "nowhere")]}, "does not exist"),
    ({"nodes": "x", "edges": []}, "list of nodes"),
])
def test_graph_validation(graph, expected):
    errors = graphs.validate(graph)
    if expected is None:
        assert errors == []
    else:
        assert any(expected in e for e in errors), errors


def deliver_all(ws):
    SendJob.objects.filter(workspace=ws, status="pending").update(scheduled_at=timezone.now())
    for job_id in SendJob.objects.filter(workspace=ws, status="pending").values_list("id", flat=True):
        sending.process_job(ws.id, job_id)


def test_full_sequence_with_wait_threading_and_completion(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp, _ = factory.campaign(ws, owner.user, box, [factory.contact(ws), factory.contact(ws)])
        later = timezone.now() + timedelta(days=1)
        services.advance_due(ws, later)
        assert SendJob.objects.count() == 2
        services.advance_due(ws, later)  # waiting on the send: nothing new
        assert SendJob.objects.count() == 2
        deliver_all(ws)
        services.advance_due(ws, later)  # reaches the wait step
        services.advance_due(ws, later + timedelta(days=1))
        assert SendJob.objects.count() == 2
        services.advance_due(ws, later + timedelta(days=3))
        follow = SendJob.objects.filter(node_id="n3")
        assert follow.count() == 2
        first = SendJob.objects.filter(node_id="n1", contact=follow[0].contact).get()
        assert follow[0].in_reply_to == first.message_id and follow[0].subject == f"Re: {first.subject}"
        deliver_all(ws)
        services.advance_due(ws, later + timedelta(days=4))
        camp.refresh_from_db()
        assert camp.status == "completed"
        assert services.list_summaries(ws)[0]["sent"] == 4


def test_conditions_tasks_ab_and_rotation(owner):
    graph = {"nodes": [
        node("start", "start"),
        node("e", "email", subject="A subject", body="Body one for you today.",
             variants=[{"key": "B", "subject": "B subject", "body": "Body two for you today."}]),
        node("c", "condition", on="click"), node("li", "linkedin_task", title="Connect"),
        node("call", "call_task", title="Call them"), node("end", "end")],
        "edges": [edge("start", "e"), edge("e", "c"), edge("c", "li", "yes"), edge("c", "call", "no"),
                  edge("li", "end"), edge("call", "end")]}
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        one, two = factory.mailbox(ws, owner.user), factory.mailbox(ws, owner.user)
        people = [factory.contact(ws) for _ in range(30)]
        camp, _ = factory.campaign(ws, owner.user, one, people, graph=graph, track_clicks=True, launch=False,
                                   mailbox_ids=[one.id, two.id])
        services.schedule(ws, camp, owner.user)
        later = timezone.now() + timedelta(days=2)
        services.advance_due(ws, later)
        assert {j.variant for j in SendJob.objects.all()} == {"A", "B"}
        assert {j.mailbox_id for j in SendJob.objects.all()} == {one.id, two.id}
        deliver_all(ws)
        clicked = SendJob.objects.first()
        sending.record_event(ws, clicked, "click")
        services.advance_due(ws, later)
        from apps.crm.services import get_task  # noqa: F401  (tasks are created through the CRM service)
        from apps.crm.models import Task
        assert Task.objects.filter(kind="linkedin").count() == 1
        assert Task.objects.filter(kind="call").count() == 29
        assert {r["label"] for r in sending.breakdown(ws, "variant")} == {"A", "B"}
        assert sending.metrics(ws, campaign_id=camp.id)["clicked"] == 1


def test_pause_resume_archive_and_edit_rules(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp, _ = factory.campaign(ws, owner.user, box, [factory.contact(ws)])
    url = f"campaigns/{camp.id}"
    assert owner.patch(url, {"name": "x"}).status_code == 409
    assert owner.post(f"{url}/pause").json()["data"]["status"] == "paused"
    with owner.ctx():
        services.advance_due(owner.workspace, timezone.now() + timedelta(days=2))
        assert SendJob.objects.count() == 0
    assert owner.post(f"{url}/resume").json()["data"]["status"] == "running"
    assert owner.post(f"{url}/archive").json()["data"]["status"] == "archived"
    with owner.ctx():
        assert set(CampaignEnrollment.objects.values_list("status", flat=True)) == {"stopped"}


def test_api_wizard_dry_run_schedule_and_block_reasons(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        good = factory.contact(ws)
        no_name = factory.contact(ws, first_name="")
        bad = factory.contact(ws)
        bad.email_status = "invalid"
        bad.save()
        lst, _ = factory.lead_list(ws, [good, no_name, bad])
    created = owner.post("campaigns", {"name": "Q1", "audience_list": str(lst.id), "mailbox_ids": [str(box.id)],
                                       "steps": factory.STEPS, "send_window": factory.ALWAYS})
    assert created.status_code == 201, created.json()
    url = f"campaigns/{created.json()['data']['id']}"
    assert created.json()["data"]["graph"]["nodes"]
    assert owner.post(f"{url}/validate").json()["data"]["valid"]
    dry = owner.post(f"{url}/dry-run").json()["data"]
    assert dry["eligible_count"] == 1 and dry["blocked_count"] == 2
    assert dry["blocked_reasons"] == {"unfilled_merge_field": 1, "email_invalid": 1}
    with owner.ctx():
        assert CampaignEnrollment.objects.count() == 0 and SendJob.objects.count() == 0
    res = owner.post(f"{url}/schedule", {})
    assert res.status_code == 202, res.json()
    assert res.json()["data"] == {"schedule_id": created.json()["data"]["id"], "eligible_count": 1,
                                  "blocked_count": 2, "status": "running"}
    assert owner.post(f"{url}/schedule", {}).status_code == 409
    listing = owner.get(f"{url}/enrollments", status="blocked").json()
    assert listing["meta"]["total"] == 2
    assert owner.get(f"{url}/stats").json()["data"]["enrollments"] == {"active": 1, "blocked": 2}
    assert owner.get("campaigns/summaries").status_code == 200
    assert owner.get("sends").status_code == 200
    assert owner.get("sends/metrics").json()["data"]["sent"] == 0


def test_validation_fails_closed(owner):
    with owner.ctx():
        ws = owner.workspace  # no sender identity, mailbox or audience yet
        row = services.create(ws, owner.user, {"name": "Empty", "steps": factory.STEPS})
        report = services.validate(ws, row)
        assert not report["valid"] and len(report["errors"]) >= 3
    res = owner.post(f"campaigns/{row.id}/schedule", {})
    assert res.status_code == 422 and res.json()["error"]["code"] == "campaign_invalid"


def test_templates_preview_copywriter_and_test_send(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        from apps.companies.services import upsert
        company = upsert(ws, {"name": "Globex", "domain": "globex.test", "industry": "Logistics"})[0]
        person = factory.contact(ws, company=company)
        person.company = company
        person.save()
    saved = owner.post("templates", {"name": "Intro", "subject": "Hi {{first_name}}", "body": "Hello there."})
    assert saved.status_code == 201
    assert owner.post("templates", {"name": "Bad", "subject": "s", "body": "{{nope}}"}).status_code == 400
    assert owner.get("templates", q="Intro").json()["meta"]["total"] == 1
    preview = owner.post("templates/preview", {"subject": "Hi {{first_name}}", "body": "At {{company_name}}",
                                               "contact_id": str(person.id)}).json()["data"]
    assert preview["subject"] == "Hi Pat" and preview["body"] == "At Globex" and preview["unfilled"] == []
    draft = owner.post("copywriter/draft", {"contact_id": str(person.id), "goal": "pipeline", "save_as": "AI"})
    data = draft.json()["data"]
    assert draft.status_code == 200 and data["claims"] and data["variant"] == "ai_grounded" and data["template_id"]
    values = {"Head of Sales", "Globex", "Logistics"}
    assert all(c["value"] in values and c["claim"] in data["body"] for c in data["claims"])
    stored = owner.get(f"templates/{data['template_id']}").json()["data"]["body"]
    assert "Globex" not in stored and "{{company_name}}" in stored and "{{first_name}}" in stored
    other = owner.post("copywriter/draft", {"contact_id": str(person.id), "goal": "x", "variant": "ungrounded"})
    assert other.json()["data"]["claims"] == []
    ok = owner.post("campaigns/test-send", {"mailbox_id": str(box.id), "recipients": [owner.user.email],
                                            "subject": "Test", "body": "Hello"})
    assert ok.json()["data"]["results"][0]["status"] == "sent", ok.json()
    stranger = owner.post("campaigns/test-send", {"mailbox_id": str(box.id), "recipients": ["x@evil.test"],
                                                  "subject": "T", "body": "b"})
    assert stranger.status_code == 422


def test_invented_claims_are_dropped():
    from apps.campaigns.copywriter import verify_claims
    facts = {"company_name": "Globex"}
    body = "You work at Globex. You raised $5m."
    claims = [{"claim": "You work at Globex.", "field": "company_name", "value": "Globex"},
              {"claim": "You raised $5m.", "field": "funding", "value": "5m"},
              {"claim": "You work at Initech.", "field": "company_name", "value": "Initech"}, "junk"]
    assert [c["value"] for c in verify_claims(claims, facts, body)] == ["Globex"]


def test_cross_tenant_and_roles(owner, outsider, viewer):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box, status="draft")
    assert outsider.client.get(owner.url(f"campaigns/{camp.id}")).status_code == 404
    assert outsider.get(f"campaigns/{camp.id}").status_code == 404
    assert outsider.patch(f"campaigns/{camp.id}", {"name": "stolen"}).status_code == 404
    assert outsider.post(f"campaigns/{camp.id}/schedule", {}).status_code == 404
    assert outsider.get("campaigns").json()["meta"]["total"] == 0
    bad = outsider.post("campaigns", {"name": "n", "mailbox_ids": [str(box.id)], "steps": factory.STEPS})
    assert bad.status_code == 201  # a foreign mailbox id is inert: it never resolves in this workspace
    with outsider.ctx():
        assert "Choose at least one active mailbox." in services.validate(
            outsider.workspace, services.require(outsider.workspace, bad.json()["data"]["id"]))["errors"]
    assert viewer.get("campaigns").status_code == 200
    assert viewer.post("campaigns", {"name": "n", "steps": []}).status_code == 403
    assert viewer.post(f"campaigns/{camp.id}/schedule", {}).status_code == 403
