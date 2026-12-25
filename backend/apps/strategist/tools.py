"""Typed tool registry (FR-AI-02).

The model can only name a tool and propose arguments. The server owns the workspace, the permission check,
argument validation, the preview, execution and undo. There is deliberately no tool that sends messages,
deletes data, manages people, money, credentials, consent or suppression.
"""
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable

from django.utils import timezone

from shared.errors import Conflict, Invalid


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    permission: str
    writes: bool
    run: Callable                    # (ws, args, actor) -> (output: dict, undo_ref: dict|None)
    params: dict = field(default_factory=dict)  # name -> {"type", "required", "max", "min", "choices"}
    preview: Callable = None         # (ws, args) -> {"before", "after"}
    undo: Callable = None            # (ws, undo_ref, actor) -> None
    undo_permission: str = None

    def schema(self):
        return {"name": self.name, "description": self.description, "permission": self.permission,
                "writes": self.writes, "undo_supported": self.undo is not None, "params": self.params}

    def validate(self, args):
        """Strict: unknown keys are rejected, so nothing like workspace_id or approval state gets through."""
        if not isinstance(args, dict):
            raise Invalid("Tool arguments must be an object.")
        unknown = set(args) - set(self.params)
        if unknown:
            raise Invalid(f"Unknown argument(s) for {self.name}: {', '.join(sorted(map(str, unknown)))[:200]}.")
        out = {}
        for name, spec in self.params.items():
            value = args.get(name)
            if value in (None, ""):
                if spec.get("required"):
                    raise Invalid(f"{self.name} needs '{name}'.")
                continue
            kind = spec["type"]
            if kind == "uuid":
                try:
                    value = str(uuid.UUID(str(value)))
                except ValueError:
                    raise Invalid(f"'{name}' must be an id.")
            elif kind == "int":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise Invalid(f"'{name}' must be a whole number.")
                if not spec.get("min", 0) <= value <= spec.get("max", 10**6):
                    raise Invalid(f"'{name}' is out of range.")
            else:
                if not isinstance(value, str) or len(value) > spec.get("max", 500):
                    raise Invalid(f"'{name}' must be text of at most {spec.get('max', 500)} characters.")
                if spec.get("choices") and value not in spec["choices"]:
                    raise Invalid(f"'{name}' must be one of: {', '.join(spec['choices'])}.")
            out[name] = value
        return out


def text(required=False, max=500, choices=None):
    return {"type": "str", "required": required, "max": max, **({"choices": choices} if choices else {})}


def ident(required=False):
    return {"type": "uuid", "required": required}


def number(min=0, max=1000):
    return {"type": "int", "required": False, "min": min, "max": max}


# ---- read tools ------------------------------------------------------------------------------------
def _funnel(ws, args, actor):
    from apps.analytics import services as analytics
    return analytics.funnel(ws), None


def _campaign_metrics(ws, args, actor):
    from apps.analytics import services as analytics
    data = analytics.campaigns(ws, args.get("days", 30))
    return {"days": data["days"], "totals": data["totals"], "rates": data["rates"],
            "campaigns": data["campaigns"]}, None


def _mailbox_health(ws, args, actor):
    from apps.mailboxes import services as mailboxes
    return {"mailboxes": mailboxes.health_summary(ws)}, None


def _pipeline(ws, args, actor):
    from apps.crm import services as crm
    return crm.forecast(ws), None


def _stale_deals(ws, args, actor):
    from apps.crm import services as crm
    days = args.get("days", 14)
    return {"days": days, "deals": [
        {"id": str(d.id), "name": d.name, "company": d.company.name, "stage": d.stage.name,
         "value": float(d.value), "days_in_stage": (timezone.now() - d.stage_changed_at).days}
        for d in crm.stale_deals(ws, days)]}, None


def _overdue_tasks(ws, args, actor):
    from apps.crm import services as crm
    return {"tasks": crm.overdue_tasks(ws)}, None


def _search_leads(ws, args, actor):
    from apps.leads import services as leads
    filters = {"status": args["status"]} if args.get("status") else {}
    rows = leads.search(ws, filters)[:args.get("limit", 10)]
    return {"leads": [{
        "id": str(r.id), "status": r.status, "score": float(r.score),
        "contact_id": str(r.contact_id) if r.contact_id else None,
        "name": f"{r.contact.first_name} {r.contact.last_name}".strip() if r.contact else "",
        "company": r.company.name if r.company else ""} for r in rows]}, None


def _search_knowledge(ws, args, actor):
    from . import rag
    return {"passages": rag.search(ws, args["query"])}, None


# ---- write tools -----------------------------------------------------------------------------------
def _lead(ws, lead_id):
    from apps.leads import services as leads
    lead = leads.get(ws, lead_id)
    if lead is None:
        raise Invalid("That lead does not exist in this workspace.")
    return lead


def _campaign(ws, campaign_id):
    from apps.campaigns import services as campaigns
    for row in campaigns.list_summaries(ws):
        if str(row["id"]) == campaign_id:
            return row
    raise Invalid("That campaign does not exist in this workspace.")


def _task_preview(ws, args):
    from apps.crm import services as crm
    if args.get("deal_id"):
        crm.get_deal(ws, args["deal_id"])
    if args.get("contact_id"):
        crm.check_entity(ws, "contact", args["contact_id"])
    return {"before": {"open_tasks_with_this_title": crm.open_task_count(ws, args["title"], args.get("deal_id"))},
            "after": {"task": args["title"], "kind": args.get("kind", "todo"),
                      "due_in_days": args.get("due_in_days", 2)}}


def _task_run(ws, args, actor):
    from apps.crm import services as crm
    task = crm.create_task(
        ws, title=args["title"], kind=args.get("kind", "todo"), contact_id=args.get("contact_id"),
        deal_id=args.get("deal_id"), assignee_id=getattr(actor, "id", None), notes=args.get("notes", ""),
        due_at=timezone.now() + timedelta(days=args.get("due_in_days", 2)), actor=actor)
    return {"task_id": str(task.id), "title": task.title}, {"task_id": str(task.id)}


def _task_undo(ws, ref, actor):
    from apps.crm import services as crm
    if crm.get_task(ws, ref["task_id"]).status != "open":
        raise Conflict("The task has already been completed or cancelled.")
    crm.update_task(ws, ref["task_id"], {"status": "cancelled"}, actor)


def _note_preview(ws, args):
    from apps.crm import services as crm
    crm.check_entity(ws, args["entity_type"], args["entity_id"])
    return {"before": {}, "after": {"note": args["body"], "on": args["entity_type"]}}


def _note_run(ws, args, actor):
    from apps.crm import services as crm
    note = crm.add_note(ws, args["entity_type"], args["entity_id"], args["body"], actor)
    return {"note_id": str(note.id)}, {"note_id": str(note.id)}


def _note_undo(ws, ref, actor):
    from apps.crm import services as crm
    crm.get_note(ws, ref["note_id"]).delete()


def _move_preview(ws, args):
    from apps.crm import services as crm
    deal = crm.get_deal(ws, args["deal_id"])
    stage = crm.get_stage(ws, args["stage_id"])
    return {"before": {"deal": deal.name, "stage": deal.stage.name}, "after": {"deal": deal.name,
                                                                               "stage": stage.name}}


def _move_run(ws, args, actor):
    from apps.crm import services as crm
    previous = str(crm.get_deal(ws, args["deal_id"]).stage_id)
    crm.move_deal(ws, args["deal_id"], args["stage_id"], actor=actor, reason=args.get("reason", ""),
                  source="strategist")
    return {"deal_id": args["deal_id"]}, {"deal_id": args["deal_id"], "from": previous, "to": args["stage_id"]}


def _move_undo(ws, ref, actor):
    from apps.crm import services as crm
    crm.move_deal(ws, ref["deal_id"], ref["from"], actor=actor, reason="Undo of strategist action",
                  source="strategist", expected_stage_id=ref["to"])


def _draft_preview(ws, args):
    return {"before": {}, "after": {"campaign": args["name"], "status": "draft", "subject": args["subject"],
                                    "body": args["body"], "follow_up_after_days": args.get("followup_days")}}


def _draft_run(ws, args, actor):
    from apps.campaigns import services as campaigns
    steps = [{"type": "email", "subject": args["subject"], "body": args["body"]}]
    if args.get("followup_days"):
        steps += [{"type": "wait", "days": args["followup_days"]},
                  {"type": "email", "subject": f"Re: {args['subject']}"[:200],
                   "body": "Hi {{first_name}},\n\nFollowing up on my note above. Is this worth a short call?"}]
    campaign = campaigns.create_draft(ws, name=args["name"], steps=steps, actor=actor)
    return {"campaign_id": str(campaign.id), "status": "draft"}, None


def _pause_preview(ws, args):
    row = _campaign(ws, args["campaign_id"])
    if row["status"] not in ("running", "scheduled"):
        raise Invalid("Only a running or scheduled campaign can be paused.")
    return {"before": {"campaign": row["name"], "status": row["status"]},
            "after": {"campaign": row["name"], "status": "paused"}}


def _pause_run(ws, args, actor):
    from apps.campaigns import services as campaigns
    _campaign(ws, args["campaign_id"])
    campaigns.pause(ws, args["campaign_id"], args.get("reason", "Paused by the strategist"), actor)
    return {"campaign_id": args["campaign_id"], "status": "paused"}, {"campaign_id": args["campaign_id"]}


def _pause_undo(ws, ref, actor):
    from apps.campaigns import services as campaigns
    campaigns.resume(ws, ref["campaign_id"], actor)


def _status_preview(ws, args):
    lead = _lead(ws, args["lead_id"])
    return {"before": {"status": lead.status}, "after": {"status": args["status"]}}


def _status_run(ws, args, actor):
    from apps.leads import services as leads
    previous = _lead(ws, args["lead_id"]).status
    leads.set_status(ws, args["lead_id"], args["status"], actor=actor)
    return {"lead_id": args["lead_id"], "status": args["status"]}, {"lead_id": args["lead_id"], "from": previous}


def _status_undo(ws, ref, actor):
    from apps.leads import services as leads
    leads.set_status(ws, ref["lead_id"], ref["from"], actor=actor)


REGISTRY = {t.name: t for t in (
    Tool("get_funnel", "Funnel counts and conversion.", "analytics.read", False, _funnel),
    Tool("get_campaign_metrics", "Campaign results for a period.", "analytics.read", False, _campaign_metrics,
         {"days": number(1, 365)}),
    Tool("get_mailbox_health", "Health of connected mailboxes.", "mailboxes.read", False, _mailbox_health),
    Tool("get_pipeline", "Deal value and forecast by stage.", "crm.read", False, _pipeline),
    Tool("list_stale_deals", "Open deals that have not moved.", "crm.read", False, _stale_deals,
         {"days": number(1, 365)}),
    Tool("list_overdue_tasks", "Open tasks past their due date.", "crm.read", False, _overdue_tasks),
    Tool("search_leads", "Highest scoring leads.", "leads.read", False, _search_leads,
         {"status": text(choices=["new", "contacted", "replied", "won", "lost"]), "limit": number(1, 50)}),
    Tool("search_knowledge", "Passages from the workspace knowledge base.", "strategist.read", False,
         _search_knowledge, {"query": text(True, 1000)}),
    Tool("create_task", "Create a follow-up task.", "crm.write", True, _task_run,
         {"title": text(True, 200), "kind": text(choices=["todo", "call", "linkedin"]), "contact_id": ident(),
          "deal_id": ident(), "due_in_days": number(0, 90), "notes": text(max=2000)},
         _task_preview, _task_undo),
    Tool("add_note", "Add a note to a contact, company or deal.", "crm.write", True, _note_run,
         {"entity_type": text(True, choices=["contact", "company", "deal"]), "entity_id": ident(True),
          "body": text(True, 4000)}, _note_preview, _note_undo),
    Tool("move_deal_stage", "Move a deal to another stage.", "crm.write", True, _move_run,
         {"deal_id": ident(True), "stage_id": ident(True), "reason": text(max=300)}, _move_preview, _move_undo),
    Tool("create_campaign_draft", "Write a campaign draft. It is never scheduled or sent.", "campaigns.write",
         True, _draft_run, {"name": text(True, 120), "subject": text(True, 200), "body": text(True, 4000),
                            "followup_days": number(1, 30)}, _draft_preview),
    Tool("pause_campaign", "Pause a running campaign.", "campaigns.write", True, _pause_run,
         {"campaign_id": ident(True), "reason": text(max=200)}, _pause_preview, _pause_undo, "campaigns.send"),
    Tool("update_lead_status", "Change a lead's status.", "leads.write", True, _status_run,
         {"lead_id": ident(True), "status": text(True, choices=["new", "contacted", "replied", "won", "lost"])},
         _status_preview, _status_undo),
)}
WRITE_TOOLS = tuple(name for name, tool in REGISTRY.items() if tool.writes)
