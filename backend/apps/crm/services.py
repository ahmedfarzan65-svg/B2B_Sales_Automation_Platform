"""Pipelines, deals, tasks, notes and timelines (FR-CRM-01..07, FR-CRM-09, FR-CRM-10, FR-CHN-08)."""
import re
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from django.db import connection, transaction
from django.db.models import Count, Max, Sum
from django.utils import timezone

from shared import outbox
from shared.cache import invalidate
from shared.errors import Conflict, Invalid, NotFound, RuleFailed

from .models import Activity, Deal, DealContact, Note, Pipeline, PipelineStage, Task

ENTITY_TYPES = ("contact", "company", "deal")
TASK_KINDS = ("todo", "linkedin", "call")
DEFAULT_STAGES = [("Lead in", 10, "open"), ("Qualified", 25, "open"), ("Meeting booked", 40, "open"),
                  ("Proposal sent", 60, "open"), ("Negotiation", 80, "open"), ("Won", 100, "won"),
                  ("Lost", 0, "lost")]


def _audit(ws, actor, action, obj, metadata=None):
    from apps.audit.services import record
    record(ws, actor, action, obj, metadata)


def _lock(key):
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [key])


def _touch(workspace_id):
    invalidate(workspace_id, "analytics")


# ---- cross-module lookups -------------------------------------------------------------------------
def _contact(ws, contact_id):
    from apps.contacts import services as contacts
    found = contacts.get(ws, contact_id)
    if found is None:
        raise Invalid("That contact does not exist in this workspace.")
    return found


def _company(ws, company_id):
    from apps.companies import services as companies
    found = companies.get(ws, company_id)
    if found is None:
        raise Invalid("That company does not exist in this workspace.")
    return found


# ---- timeline -------------------------------------------------------------------------------------
def log_activity(ws_id, entity_type, entity_id, activity_type, summary, payload=None, actor=None):
    """FR-CRM-05. Contact activities are also written to the contact's company timeline."""
    if entity_type not in ENTITY_TYPES:
        raise Invalid("Unknown entity type.")
    actor = actor if getattr(actor, "is_authenticated", False) else None
    fields = dict(workspace_id=ws_id, activity_type=activity_type[:30], summary=summary[:300], actor=actor,
                  occurred_at=timezone.now())
    row = Activity.objects.create(entity_type=entity_type, entity_id=entity_id, payload=payload or {}, **fields)
    if entity_type == "contact":
        from apps.tenancy.services import get_workspace
        try:
            from apps.contacts import services as contacts
        except ImportError:  # pragma: no cover
            return row
        contact = contacts.get(get_workspace(ws_id), entity_id)
        if contact is not None and contact.company_id:
            Activity.objects.create(entity_type="company", entity_id=contact.company_id,
                                    payload={**(payload or {}), "contact_id": str(entity_id)}, **fields)
    return row


def timeline(ws, entity_type, entity_id):
    if entity_type not in ENTITY_TYPES:
        raise Invalid("Unknown entity type.")
    return (Activity.objects.select_related("actor")
            .filter(workspace_id=ws.id, entity_type=entity_type, entity_id=entity_id)
            .order_by("-occurred_at", "-created_at"))


def check_entity(ws, entity_type, entity_id):
    if entity_type == "contact":
        return _contact(ws, entity_id)
    if entity_type == "company":
        return _company(ws, entity_id)
    if entity_type == "deal":
        return get_deal(ws, entity_id)
    raise Invalid("Unknown entity type.")


# ---- pipelines ------------------------------------------------------------------------------------
@transaction.atomic
def ensure_default_pipeline(ws):
    """Created lazily on first use; the advisory lock stops two requests creating two."""
    found = Pipeline.objects.filter(workspace_id=ws.id, is_default=True).first()
    if found:
        return found
    _lock(f"{ws.id}:pipeline")
    found = Pipeline.objects.filter(workspace_id=ws.id, is_default=True).first()
    if found:
        return found
    pipeline = Pipeline.objects.create(workspace_id=ws.id, name="Sales pipeline", is_default=True)
    PipelineStage.objects.bulk_create([
        PipelineStage(workspace_id=ws.id, pipeline=pipeline, name=name, sort_order=i, probability=p, kind=kind)
        for i, (name, p, kind) in enumerate(DEFAULT_STAGES)])
    return pipeline


def get_pipeline(ws, pipeline_id):
    found = Pipeline.objects.filter(workspace_id=ws.id, id=pipeline_id).first()
    if found is None:
        raise NotFound()
    return found


def get_stage(ws, stage_id):
    found = PipelineStage.objects.filter(workspace_id=ws.id, id=stage_id).first()
    if found is None:
        raise Invalid("That stage does not exist in this workspace.")
    return found


@transaction.atomic
def create_pipeline(ws, name, stages, actor=None):
    ensure_default_pipeline(ws)
    pipeline = Pipeline.objects.create(workspace_id=ws.id, name=name)
    rows = stages or [{"name": n, "probability": p, "kind": k} for n, p, k in DEFAULT_STAGES]
    for i, s in enumerate(rows):
        PipelineStage.objects.create(workspace_id=ws.id, pipeline=pipeline, name=s["name"], sort_order=i,
                                     probability=s.get("probability", 0), kind=s.get("kind", "open"))
    _audit(ws, actor, "pipeline.created", pipeline)
    return pipeline


@transaction.atomic
def delete_pipeline(ws, pipeline_id, actor=None):
    pipeline = get_pipeline(ws, pipeline_id)
    if pipeline.is_default:
        raise RuleFailed("The default pipeline cannot be deleted.")
    if Deal.objects.filter(workspace_id=ws.id, stage__pipeline=pipeline).exists():
        raise RuleFailed("Move or delete the deals in this pipeline first.")
    _audit(ws, actor, "pipeline.deleted", pipeline)
    pipeline.delete()


@transaction.atomic
def add_stage(ws, pipeline_id, *, name, probability=0, kind="open", actor=None):
    pipeline = get_pipeline(ws, pipeline_id)
    _lock(f"{pipeline.id}:stages")
    last = pipeline.stages.aggregate(m=Max("sort_order"))["m"]
    stage = PipelineStage.objects.create(workspace_id=ws.id, pipeline=pipeline, name=name, kind=kind,
                                         probability=probability, sort_order=0 if last is None else last + 1)
    _audit(ws, actor, "stage.created", stage)
    return stage


@transaction.atomic
def reorder_stages(ws, pipeline_id, stage_ids, actor=None):
    """FR-CRM-01: the full ordered list of stage ids."""
    pipeline = get_pipeline(ws, pipeline_id)
    stages = {s.id: s for s in pipeline.stages.select_for_update()}
    if len(stage_ids) != len(stages) or set(stage_ids) != set(stages):
        raise Invalid("Send every stage of the pipeline exactly once.")
    for i, stage_id in enumerate(stage_ids):
        stages[stage_id].sort_order = i
    PipelineStage.objects.bulk_update(stages.values(), ["sort_order"])
    _audit(ws, actor, "pipeline.reordered", pipeline)


@transaction.atomic
def delete_stage(ws, stage_id, actor=None):
    stage = PipelineStage.objects.select_for_update().filter(workspace_id=ws.id, id=stage_id).first()
    if stage is None:
        raise NotFound()
    if stage.deals.exists():
        raise RuleFailed("Move the deals out of this stage before deleting it.")
    if stage.pipeline.stages.count() <= 1:
        raise RuleFailed("A pipeline needs at least one stage.")
    _audit(ws, actor, "stage.deleted", stage)
    stage.delete()


# ---- deals ----------------------------------------------------------------------------------------
def get_deal(ws, deal_id):
    found = (Deal.objects.select_related("company", "stage", "owner")
             .filter(workspace_id=ws.id, id=deal_id).first())
    if found is None:
        raise NotFound()
    return found


def set_deal_contacts(ws, deal, contact_ids):
    ids = list(dict.fromkeys(contact_ids))
    for contact_id in ids:
        _contact(ws, contact_id)
    DealContact.objects.filter(deal=deal).exclude(contact_id__in=ids).delete()
    have = set(DealContact.objects.filter(deal=deal).values_list("contact_id", flat=True))
    DealContact.objects.bulk_create([DealContact(workspace_id=ws.id, deal=deal, contact_id=c)
                                     for c in ids if str(c) not in {str(h) for h in have}])


@transaction.atomic
def create_deal(ws, *, company_id, name, value=0, contact_ids=(), stage_id=None, actor=None,
                owner_id=None, close_date=None, currency="USD"):
    """FR-CRM-02."""
    company = _company(ws, company_id)
    value = Decimal(str(value or 0))
    if value < 0:
        raise Invalid("Deal value cannot be negative.")
    if stage_id:
        stage = get_stage(ws, stage_id)
    else:
        stage = ensure_default_pipeline(ws).stages.order_by("sort_order").first()
    if owner_id:
        from apps.tenancy.services import require_member
        require_member(ws, owner_id)
    elif actor is not None and getattr(actor, "is_authenticated", False):
        owner_id = actor.id
    deal = Deal.objects.create(workspace_id=ws.id, company_id=company.id, stage=stage, name=name, value=value,
                               owner_id=owner_id, close_date=close_date, currency=currency)
    set_deal_contacts(ws, deal, contact_ids)
    for entity, entity_id in (("deal", deal.id), ("company", company.id)):
        log_activity(ws.id, entity, entity_id, "deal_created", f"Deal '{name}' created in {stage.name}",
                     {"deal_id": str(deal.id)}, actor)
    _audit(ws, actor, "deal.created", deal)
    _touch(ws.id)
    return deal


@transaction.atomic
def move_deal(ws, deal_id, stage_id, *, actor=None, reason="", source="manual", expected_stage_id=None):
    """FR-CRM-03 / FR-CRM-06: reason and source are kept on the timeline and audit log."""
    deal = Deal.objects.select_for_update().filter(workspace_id=ws.id, id=deal_id).first()
    if deal is None:
        raise NotFound()
    if expected_stage_id and str(deal.stage_id) != str(expected_stage_id):
        raise Conflict("Someone else moved this deal. Reload and try again.")
    stage = get_stage(ws, stage_id)
    if stage.id == deal.stage_id:
        return deal
    old = get_stage(ws, deal.stage_id)
    deal.stage, deal.stage_changed_at = stage, timezone.now()
    deal.save(update_fields=["stage", "stage_changed_at", "updated_at"])
    detail = {"deal_id": str(deal.id), "from": str(old.id), "to": str(stage.id), "from_name": old.name,
              "to_name": stage.name, "reason": reason, "source": source}
    for entity, entity_id in (("deal", deal.id), ("company", deal.company_id)):
        log_activity(ws.id, entity, entity_id, "stage_changed",
                     f"'{deal.name}' moved from {old.name} to {stage.name}", detail, actor)
    _audit(ws, actor, "deal.stage_changed", deal, {"from": old.name, "to": stage.name, "reason": reason,
                                                   "source": source})
    outbox.emit(ws.id, "deal.stage_changed", deal,
                {"deal_id": str(deal.id), "from": str(old.id), "to": str(stage.id)})
    _touch(ws.id)
    return deal


@transaction.atomic
def update_deal(ws, deal_id, data, actor=None):
    deal = Deal.objects.select_for_update().filter(workspace_id=ws.id, id=deal_id).first()
    if deal is None:
        raise NotFound()
    if data.get("owner_id"):
        from apps.tenancy.services import require_member
        require_member(ws, data["owner_id"])
    if "contact_ids" in data:
        set_deal_contacts(ws, deal, data["contact_ids"])
    for field in ("name", "value", "currency", "close_date", "owner_id"):
        if field in data:
            setattr(deal, field, data[field])
    deal.save()
    _audit(ws, actor, "deal.updated", deal, {"fields": sorted(data)})
    _touch(ws.id)
    return deal


@transaction.atomic
def delete_deal(ws, deal_id, actor=None):
    deal = get_deal(ws, deal_id)
    _audit(ws, actor, "deal.deleted", deal, {"name": deal.name})
    deal.delete()
    _touch(ws.id)


@transaction.atomic
def merge_deals(ws, primary_id, duplicate_ids, actor=None):
    """Keep the primary deal's name, stage and value; bring over contacts, tasks, notes and history."""
    ids = [i for i in dict.fromkeys(str(d) for d in duplicate_ids) if i != str(primary_id)]
    if not ids:
        raise Invalid("Choose at least one other deal to merge.")
    # Lock in id order so two opposite merges cannot deadlock.
    rows = {str(d.id): d for d in Deal.objects.select_for_update().filter(
        workspace_id=ws.id, id__in=[str(primary_id), *ids]).order_by("id")}
    if len(rows) != len(ids) + 1:
        raise NotFound("One of those deals was not found.")
    primary = rows[str(primary_id)]
    duplicates = [rows[i] for i in ids]
    if any(d.company_id != primary.company_id for d in duplicates):
        raise RuleFailed("Only deals for the same company can be merged.")
    merged = [{"id": str(d.id), "name": d.name, "value": str(d.value), "currency": d.currency} for d in duplicates]
    contacts = list(DealContact.objects.filter(workspace_id=ws.id, deal_id__in=[primary.id, *ids])
                    .values_list("contact_id", flat=True))
    for dup in duplicates:
        primary.close_date = primary.close_date or dup.close_date
        primary.owner_id = primary.owner_id or dup.owner_id
    primary.save()
    set_deal_contacts(ws, primary, contacts)
    Task.objects.filter(workspace_id=ws.id, deal_id__in=ids).update(deal_id=primary.id)
    for model in (Note, Activity):
        model.objects.filter(workspace_id=ws.id, entity_type="deal", entity_id__in=ids).update(entity_id=primary.id)
    for dup in duplicates:
        dup.delete()
    names = ", ".join(f"'{m['name']}'" for m in merged)
    log_activity(ws.id, "deal", primary.id, "deal_merged", f"Merged {names} into '{primary.name}'",
                 {"merged": merged}, actor)
    _audit(ws, actor, "deal.merged", primary, {"merged": merged})
    _touch(ws.id)
    return primary


def filter_deals(ws, filters=None):
    """FR-CRM-10: pipeline, stage, owner, close date range, free text."""
    f = filters or {}
    qs = Deal.objects.filter(workspace_id=ws.id)
    for key, lookup in (("pipeline_id", "stage__pipeline_id"), ("stage_id", "stage_id"), ("owner_id", "owner_id"),
                        ("company_id", "company_id"), ("close_from", "close_date__gte"),
                        ("close_to", "close_date__lte")):
        if f.get(key):
            qs = qs.filter(**{lookup: f[key]})
    if f.get("contact_id"):
        qs = qs.filter(id__in=DealContact.objects.filter(contact_id=f["contact_id"]).values("deal_id"))
    if f.get("q"):
        qs = qs.filter(name__icontains=f["q"])
    return qs


def pipeline_summary(ws, pipeline_id=None, filters=None):
    """FR-CRM-09: count, total value and probability-weighted forecast per stage."""
    pipeline = get_pipeline(ws, pipeline_id) if pipeline_id else ensure_default_pipeline(ws)
    rows = {r["stage_id"]: r for r in filter_deals(ws, {**(filters or {}), "pipeline_id": pipeline.id})
            .values("stage_id").annotate(count=Count("id"), value=Sum("value"))}
    out = []
    for stage in pipeline.stages.order_by("sort_order"):
        value = (rows.get(stage.id) or {}).get("value") or Decimal(0)
        out.append({"stage_id": str(stage.id), "name": stage.name, "kind": stage.kind,
                    "probability": float(stage.probability), "count": (rows.get(stage.id) or {}).get("count", 0),
                    "value": float(value), "weighted": float(round(value * stage.probability / 100, 2))})
    return out


def forecast(ws, pipeline_id=None, filters=None):
    stages = pipeline_summary(ws, pipeline_id, filters)
    open_ = [s for s in stages if s["kind"] == "open"]
    return {"stages": stages,
            "open_count": sum(s["count"] for s in open_),
            "open_value": round(sum(s["value"] for s in open_), 2),
            "weighted_value": round(sum(s["weighted"] for s in open_), 2),
            "won_value": round(sum(s["value"] for s in stages if s["kind"] == "won"), 2),
            "lost_value": round(sum(s["value"] for s in stages if s["kind"] == "lost"), 2)}


def deal_count(ws):
    return Deal.objects.filter(workspace_id=ws.id).count()


def stale_deals(ws, days=14, limit=20):
    cutoff = timezone.now() - timezone.timedelta(days=days)
    return list(Deal.objects.select_related("stage", "company")
                .filter(workspace_id=ws.id, stage__kind="open", stage_changed_at__lt=cutoff)
                .order_by("stage_changed_at")[:limit])


# ---- tasks ----------------------------------------------------------------------------------------
@transaction.atomic
def create_task(ws, *, title, kind="todo", contact_id=None, deal_id=None, assignee_id=None, due_at=None,
                notes="", actor=None):
    """FR-CRM-04: every task has an owner and a due date, including those created by automations."""
    if kind not in TASK_KINDS:
        raise Invalid("Unknown task kind.")
    if contact_id:
        _contact(ws, contact_id)
    if deal_id:
        get_deal(ws, deal_id)
    if assignee_id:
        from apps.tenancy.services import require_member
        require_member(ws, assignee_id)
    else:
        from apps.tenancy.services import member_ids
        assignee_id = next(iter(member_ids(ws.id, "members.manage_owners")), None)
    due_at = due_at or timezone.now() + timedelta(days=1)
    task = Task.objects.create(workspace_id=ws.id, title=title[:200], kind=kind, contact_id=contact_id,
                               deal_id=deal_id, assignee_id=assignee_id, due_at=due_at, notes=notes)
    for entity, entity_id in (("contact", contact_id), ("deal", deal_id)):
        if entity_id:
            log_activity(ws.id, entity, entity_id, "task_created", f"Task added: {task.title}",
                         {"task_id": str(task.id), "kind": kind}, actor)
    return task


def get_task(ws, task_id, lock=False):
    qs = Task.objects.filter(workspace_id=ws.id, id=task_id)
    task = (qs.select_for_update() if lock else qs).first()
    if task is None:
        raise NotFound()
    return task


@transaction.atomic
def update_task(ws, task_id, data, actor=None):
    task = get_task(ws, task_id, lock=True)
    if data.get("assignee_id"):
        from apps.tenancy.services import require_member
        require_member(ws, data["assignee_id"])
    was = task.status
    for field in ("title", "assignee_id", "due_at", "notes", "status"):
        if field in data:
            setattr(task, field, data[field])
    if task.status != was:
        task.completed_at = timezone.now() if task.status == "done" else None
    task.save()
    return task


@transaction.atomic
def complete_task(ws, task_id, note="", actor=None):
    """FR-CHN-07/08: the completion note goes on the contact's activity log."""
    task = get_task(ws, task_id, lock=True)
    if task.status != "open":
        raise Conflict("This task is already closed.")
    task.status, task.completed_at = "done", timezone.now()
    if note:
        task.notes = f"{task.notes}\n{note}".strip()
    task.save(update_fields=["status", "completed_at", "notes"])
    label = {"linkedin": "LinkedIn task", "call": "Call task"}.get(task.kind, "Task")
    for entity, entity_id in (("contact", task.contact_id), ("deal", task.deal_id)):
        if entity_id:
            log_activity(ws.id, entity, entity_id, "task_completed", f"{label} completed: {task.title}",
                         {"task_id": str(task.id), "kind": task.kind, "note": note}, actor)
    return task


# ---- notes ----------------------------------------------------------------------------------------
# "@jane" (the part of a member's email before the @, when no other member shares it) or "@jane@acme.com".
MENTION = re.compile(r"(?<![\w@.+-])@([A-Za-z0-9_%+-][A-Za-z0-9._%+-]*(?:@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)?)")


def mentioned_members(ws, body):
    """Members named in a note. Unknown or ambiguous handles are ignored."""
    handles = {m.rstrip(".").lower() for m in MENTION.findall(body or "")}
    if not handles:
        return []
    from apps.tenancy.services import member_directory
    members = member_directory(ws.id)
    locals_ = Counter(m["email"].split("@")[0].lower() for m in members)
    return [m for m in members
            if m["email"].lower() in handles
            or (locals_[m["email"].split("@")[0].lower()] == 1 and m["email"].split("@")[0].lower() in handles)]


def _entity_link(ws, entity_type, entity_id):
    path = {"contact": "contacts", "company": "companies", "deal": "pipeline/deals"}[entity_type]
    return f"/app/w/{ws.id}/{path}/{entity_id}"


def _notify_mentions(ws, note, actor, previous_body=""):
    """Each newly named person is notified once. Writing your own name does nothing."""
    from apps.tenancy.services import notify
    seen = {m["user_id"] for m in mentioned_members(ws, previous_body)}
    actor_id = getattr(actor, "id", None)
    author = getattr(actor, "full_name", "") or getattr(actor, "email", "") or "A teammate"
    fresh = [m for m in mentioned_members(ws, note.body) if m["user_id"] not in seen and m["user_id"] != actor_id]
    for member in fresh:
        notify(ws.id, "mention", f"{author} mentioned you in a note", note.body,
               _entity_link(ws, note.entity_type, note.entity_id), member["user_id"])
    return [m["name"] for m in fresh]


@transaction.atomic
def update_note(ws, note, body, actor=None):
    previous, note.body = note.body, body
    note.save(update_fields=["body"])
    note.mentioned = _notify_mentions(ws, note, actor, previous)
    return note


@transaction.atomic
def add_note(ws, entity_type, entity_id, body, actor=None):
    """FR-CRM-07."""
    check_entity(ws, entity_type, entity_id)
    note = Note.objects.create(workspace_id=ws.id, entity_type=entity_type, entity_id=entity_id, body=body,
                               author=actor if getattr(actor, "is_authenticated", False) else None)
    log_activity(ws.id, entity_type, entity_id, "note", f"Note: {body[:120]}", {"note_id": str(note.id)}, actor)
    note.mentioned = _notify_mentions(ws, note, actor)
    return note


def notes(ws, entity_type, entity_id):
    return Note.objects.select_related("author").filter(workspace_id=ws.id, entity_type=entity_type,
                                                        entity_id=entity_id).order_by("-created_at")


def get_note(ws, note_id):
    note = Note.objects.filter(workspace_id=ws.id, id=note_id).first()
    if note is None:
        raise NotFound()
    return note


def overdue_tasks(ws, limit=20):
    return [{"id": str(t.id), "title": t.title, "due_at": t.due_at.isoformat()}
            for t in Task.objects.filter(workspace_id=ws.id, status="open", due_at__lt=timezone.now())
            .order_by("due_at")[:limit]]


def open_task_count(ws, title, deal_id=None):
    qs = Task.objects.filter(workspace_id=ws.id, status="open", title=title)
    return (qs.filter(deal_id=deal_id) if deal_id else qs).count()


def erase_contact(workspace_id, contact_id):
    """DSAR and retention (FR-CMP-06/07): notes and timeline text about a person go with the person."""
    Note.objects.filter(workspace_id=workspace_id, entity_type="contact", entity_id=contact_id).delete()
    Activity.objects.filter(workspace_id=workspace_id, entity_type="contact", entity_id=contact_id).delete()
    Activity.objects.filter(workspace_id=workspace_id, payload__contact_id=str(contact_id)).delete()


@transaction.atomic
def merge_contact(ws, from_contact_id, to_contact_id):
    """Move deals, tasks, notes and timeline to the surviving contact. Call before deleting the duplicate."""
    linked = DealContact.objects.filter(workspace_id=ws.id, contact_id=to_contact_id).values("deal_id")
    DealContact.objects.filter(workspace_id=ws.id, contact_id=from_contact_id).exclude(deal_id__in=linked) \
        .update(contact_id=to_contact_id)
    Task.objects.filter(workspace_id=ws.id, contact_id=from_contact_id).update(contact_id=to_contact_id)
    for model in (Note, Activity):
        model.objects.filter(workspace_id=ws.id, entity_type="contact", entity_id=from_contact_id) \
            .update(entity_id=to_contact_id)


def contact_ids_on_deals(ws):
    """Contacts that are part of a deal; retention keeps them while the deal record exists."""
    return list(DealContact.objects.filter(workspace_id=ws.id).values_list("contact_id", flat=True).order_by().distinct())


def evaluate_lead_scoring(seed=7, n=400):
    """RQ3: live score against baselines on seeded synthetic leads. Outcomes depend on fit and engagement."""
    import random

    from .scoring import evaluate
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        fit, engagement = rng.uniform(0, 100), rng.uniform(0, 100) * (rng.random() < 0.5)
        converted = rng.random() < 0.02 + 0.25 * (fit / 100) ** 2 + 0.25 * (engagement / 100)
        rows.append({"id": i, "fit_score": fit, "engagement_score": engagement, "score": 0.7 * fit + 0.3 * engagement,
                     "created_at": i, "status": "replied" if converted else "contacted"})
    return evaluate(rows)


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "pipelines": rows(m.Pipeline, ws, "name is_default"),
        "pipeline_stages": rows(m.PipelineStage, ws, "pipeline name sort_order probability kind"),
        "deals": rows(m.Deal, ws, "company stage name value currency close_date owner stage_changed_at updated_at"),
        "deal_contacts": rows(m.DealContact, ws, "deal contact"),
        "tasks": rows(m.Task, ws, "title kind assignee contact deal due_at status notes completed_at"),
        "activities": rows(m.Activity, ws, "entity_type entity_id activity_type summary payload actor occurred_at"),
        "notes": rows(m.Note, ws, "entity_type entity_id body author"),
        "automation_rules": rows(m.AutomationRule, ws, "name trigger conditions actions enabled created_by"),
    }
