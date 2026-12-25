"""User-defined CRM automations: a small fixed set of triggers and actions (blueprint 18.2).

Rules run in the worker from outbox events, each in its own savepoint so a broken rule cannot block the
others or webhook delivery. No action emits an event that a rule listens to, so rules cannot loop.
Rules never send anything outside the workspace.
"""
import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from shared.errors import APIError, Invalid, NotFound, RuleFailed

from . import services
from .models import AutomationRule, DealContact

log = logging.getLogger("worker")

TRIGGERS = {"reply_received": "A reply arrives", "deal_stage_changed": "A deal changes stage",
            "lead_created": "A lead is added"}
ACTIONS = ("create_task", "notify", "set_lead_status")
REPLY_LABELS = ("interested", "meeting_request", "question", "not_interested", "out_of_office", "unsubscribe")
LEAD_STATUSES = ("contacted", "replied", "won", "lost")
AUTOMATIC_REPLIES = ("out_of_office", "bounce_or_other")
SURE = 0.85  # the same bar the inbox uses before it acts on a classification
MAX_RULES = 30
MAX_ACTIONS = 3


def queryset(ws):
    return AutomationRule.objects.filter(workspace_id=ws.id).order_by("name", "id")


def require(ws, rule_id):
    rule = queryset(ws).filter(id=rule_id).first()
    if rule is None:
        raise NotFound()
    return rule


def _member(ws, user_id):
    from apps.tenancy.services import require_member
    require_member(ws, user_id)
    return str(user_id)


def _conditions(ws, trigger, value):
    value = value or {}
    if trigger == "reply_received" and value.get("labels"):
        labels = list(dict.fromkeys(value["labels"]))
        if set(labels) - set(REPLY_LABELS):
            raise Invalid("Unknown reply type.", fields={"conditions": ["Unknown reply type."]})
        return {"labels": labels}
    if trigger == "deal_stage_changed" and value.get("stage_id"):
        return {"stage_id": str(services.get_stage(ws, value["stage_id"]).id)}
    return {}


def _action(ws, item):
    kind = item.get("type")
    if kind == "create_task":
        title = str(item.get("title") or "").strip()[:200]
        if not title:
            raise Invalid("A task needs a title.", fields={"actions": ["Task title is required."]})
        out = {"type": kind, "title": title, "due_in_days": int(item.get("due_in_days", 1))}
        if item.get("assignee_id"):
            out["assignee_id"] = _member(ws, item["assignee_id"])
        return out
    if kind == "notify":
        message = str(item.get("message") or "").strip()[:200]
        if not message:
            raise Invalid("A notification needs a message.", fields={"actions": ["Message is required."]})
        out = {"type": kind, "message": message}
        if item.get("user_id"):
            out["user_id"] = _member(ws, item["user_id"])
        return out
    if kind == "set_lead_status":
        if item.get("status") not in LEAD_STATUSES:
            raise Invalid("Choose a lead status.", fields={"actions": ["Unknown lead status."]})
        return {"type": kind, "status": item["status"]}
    raise Invalid("Unknown action.", fields={"actions": ["Unknown action."]})


@transaction.atomic
def save(ws, actor, data, rule=None):
    """Create a rule, or update the given one with the supplied fields."""
    from apps.audit.services import record
    creating = rule is None
    if creating:
        if queryset(ws).count() >= MAX_RULES:
            raise RuleFailed(f"A workspace can have at most {MAX_RULES} rules.")
        rule = AutomationRule(workspace_id=ws.id, created_by=actor)
    trigger = data.get("trigger", rule.trigger)
    if trigger not in TRIGGERS:
        raise Invalid("Unknown trigger.", fields={"trigger": ["Unknown."]})
    if "conditions" in data or trigger != rule.trigger:
        rule.conditions = _conditions(ws, trigger, data.get("conditions"))
    rule.trigger = trigger
    if "actions" in data:
        if not 1 <= len(data["actions"]) <= MAX_ACTIONS:
            raise Invalid(f"Give 1 to {MAX_ACTIONS} actions.", fields={"actions": ["Invalid."]})
        rule.actions = [_action(ws, a) for a in data["actions"]]
    for field in ("name", "enabled"):
        if field in data:
            setattr(rule, field, data[field])
    rule.last_error = ""
    rule.save()
    record(ws, actor, "automation.created" if creating else "automation.updated", rule,
           {"trigger": rule.trigger, "enabled": rule.enabled})
    return rule


@transaction.atomic
def delete(ws, rule, actor):
    from apps.audit.services import record
    record(ws, actor, "automation.deleted", rule, {"name": rule.name})
    rule.delete()


# ---- running --------------------------------------------------------------------------------------
def _matches(rule, payload):
    if rule.trigger == "reply_received":
        labels = rule.conditions.get("labels")
        if labels:
            return payload.get("label") in labels and float(payload.get("confidence") or 0) >= SURE
        return payload.get("label") not in AUTOMATIC_REPLIES
    if rule.trigger == "deal_stage_changed":
        stage = rule.conditions.get("stage_id")
        return not stage or payload.get("to") == stage
    return True


def _subject(ws, trigger, payload):
    """What the event is about: {contact_id, deal_id, contact_ids, link}; None when it is gone."""
    from apps.leads import services as leads
    base = f"/app/w/{ws.id}"
    if trigger == "reply_received":
        contact_id = payload.get("contact_id")
        return {"contact_id": contact_id, "deal_id": None, "contact_ids": [contact_id] if contact_id else [],
                "owner_id": None, "link": f"{base}/inbox?thread={payload.get('thread_id')}"}
    if trigger == "deal_stage_changed":
        try:
            deal = services.get_deal(ws, payload.get("deal_id"))
        except NotFound:
            return None
        ids = list(DealContact.objects.filter(deal=deal).values_list("contact_id", flat=True))
        return {"contact_id": None, "deal_id": deal.id, "contact_ids": ids, "owner_id": deal.owner_id,
                "link": f"{base}/pipeline/deals/{deal.id}"}
    lead = leads.get(ws, payload.get("lead_id"))
    if lead is None:
        return None
    return {"contact_id": lead.contact_id, "deal_id": None, "lead": lead,
            "contact_ids": [lead.contact_id] if lead.contact_id else [], "owner_id": lead.owner_id,
            "link": f"{base}/leads/{lead.id}"}


def _apply(ws, rule, action, subject):
    from apps.leads import services as leads
    from apps.tenancy.services import member_ids, notify
    if action["type"] == "create_task":
        owner = subject["owner_id"]
        if owner and owner not in member_ids(ws.id):
            owner = None  # an owner who has left must not break the rule
        services.create_task(ws, title=action["title"], contact_id=subject["contact_id"], deal_id=subject["deal_id"],
                             assignee_id=action.get("assignee_id") or owner,
                             due_at=timezone.now() + timedelta(days=action["due_in_days"]),
                             notes=f"Created by the rule '{rule.name}'.")
    elif action["type"] == "notify":
        notify(ws.id, "automation", action["message"], f"Rule: {rule.name}", subject["link"], action.get("user_id"))
    else:
        targets = [subject["lead"]] if subject.get("lead") else [
            leads.for_contact(ws, c) for c in subject["contact_ids"]]
        for lead in targets:
            if lead is not None and lead.status not in ("won", "suppressed", action["status"]):
                leads.set_status(ws, lead, action["status"])


def run(ws, trigger, payload):
    ran = 0
    for rule in queryset(ws).filter(trigger=trigger, enabled=True):
        if not _matches(rule, payload):
            continue
        subject = _subject(ws, trigger, payload)
        if subject is None:
            break
        error = ""
        try:
            with transaction.atomic():
                for action in rule.actions:
                    _apply(ws, rule, action, subject)
            ran += 1
        except APIError as exc:
            error = str(exc.detail)[:300]
        except Exception:
            log.exception("automation rule %s failed", rule.id)
            error = "The rule failed unexpectedly."
        AutomationRule.objects.filter(id=rule.id).update(
            run_count=F("run_count") + (0 if error else 1), last_run_at=timezone.now(), last_error=error)
    return ran
