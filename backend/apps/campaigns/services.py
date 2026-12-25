"""CampaignService / SequenceEngine (FR-SEQ-01..11, FR-SND-05/07/08, FR-MBX-09, FR-CHN-04/05)."""
import hashlib
import logging
from datetime import timedelta
from types import SimpleNamespace

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from shared import outbox
from shared.errors import Conflict, Invalid, NotFound, RuleFailed
from shared.windows import DEFAULT

from . import content, graph as graphs
from .models import Campaign, CampaignEnrollment, MessageTemplate, Sequence

log = logging.getLogger("worker")
MAX_STEPS_PER_ENROLLMENT = 100
MAX_AUDIENCE = 100_000
STOP_STATUS = {"replied": "replied", "unsubscribed": "unsubscribed", "bounced": "bounced"}


def queryset(ws):
    return Campaign.objects.filter(workspace_id=ws.id).order_by("-created_at")


def require(ws, campaign_id):
    campaign = queryset(ws).filter(id=campaign_id).first()
    if campaign is None:
        raise NotFound()
    return campaign


def running_ids(ws):
    return list(queryset(ws).filter(status="running").values_list("id", flat=True))


def sequence_of(campaign):
    return Sequence.objects.filter(campaign=campaign).order_by("-version_no").first()


def list_summaries(ws):
    from apps.sending.services import breakdown
    stats = {row["key"]: row for row in breakdown(ws, "campaign")}
    empty = {"sent": 0, "replied": 0, "bounced": 0}
    return [{"id": str(c.id), "name": c.name, "status": c.status,
             **{k: stats.get(str(c.id), empty)[k] for k in empty}} for c in queryset(ws)]


def _audit(ws, actor, action, obj, metadata=None):
    from apps.audit.services import record
    record(ws, actor, action, obj, metadata)


def save_graph(campaign, graph):
    """Draft campaigns edit in place; a launched one gets a new version so running contacts keep theirs."""
    errors = graphs.shape_errors(graph)
    if errors:
        raise Invalid(errors[0])
    current = sequence_of(campaign)
    if current is None:
        return Sequence.objects.create(workspace_id=campaign.workspace_id, campaign=campaign, graph=graph)
    if campaign.status == "draft" and current.status == "draft":
        current.graph = graph
        current.save(update_fields=["graph"])
        return current
    return Sequence.objects.create(workspace_id=campaign.workspace_id, campaign=campaign, graph=graph,
                                   version_no=current.version_no + 1)


EDITABLE = ("name", "audience_list", "mailbox_ids", "send_window", "timezone", "track_opens", "track_clicks",
            "cooldown_days", "start_at", "icp_version")


@transaction.atomic
def create(ws, actor, data):
    data = dict(data)
    graph = data.pop("graph", None)
    steps = data.pop("steps", None)
    fields = {k: v for k, v in data.items() if k in EDITABLE}
    fields.setdefault("timezone", ws.timezone)
    fields["send_window"] = fields.get("send_window") or ws.default_send_window or DEFAULT
    fields["mailbox_ids"] = [str(m) for m in fields.get("mailbox_ids", [])]
    campaign = Campaign.objects.create(workspace_id=ws.id, created_by=actor, **fields)
    save_graph(campaign, graph or graphs.from_steps(steps or []))
    _audit(ws, actor, "campaign.created", campaign)
    return campaign


def create_draft(ws, *, name, audience_list_id=None, steps, actor):
    """Contract used by the strategist."""
    data = {"name": name, "steps": steps}
    if audience_list_id:
        from apps.lists.services import get as get_list
        audience = get_list(ws, audience_list_id)
        if audience is None:
            raise Invalid("That lead list does not exist.")
        data["audience_list"] = audience
    return create(ws, actor, data)


@transaction.atomic
def update(ws, campaign, actor, data):
    if campaign.status not in ("draft", "paused", "scheduled"):
        raise Conflict("Pause the campaign before editing it.")
    data = dict(data)
    graph = data.pop("graph", None)
    steps = data.pop("steps", None)
    if campaign.status != "draft" and "audience_list" in data:
        raise Conflict("The audience cannot change after launch.")
    for key, value in data.items():
        if key in EDITABLE:
            setattr(campaign, key, [str(m) for m in value] if key == "mailbox_ids" else value)
    campaign.save()
    if graph is not None or steps is not None:
        graph = graph if graph is not None else graphs.from_steps(steps)
        if campaign.status != "draft":
            problems = graphs.validate(graph, track_opens=campaign.track_opens, track_clicks=campaign.track_clicks)
            if problems:
                raise RuleFailed(problems[0], code="invalid_sequence")
        save_graph(campaign, graph)
    _audit(ws, actor, "campaign.updated", campaign, {"fields": sorted(data)})
    return campaign


def delete(ws, campaign, actor):
    if campaign.status != "draft":
        raise Conflict("Only drafts can be deleted. Archive this campaign instead.")
    _audit(ws, actor, "campaign.deleted", campaign, {"name": campaign.name})
    campaign.delete()


# Content -------------------------------------------------------------------------

def _resolve_content(ws, option):
    """(template|None, subject, body) for an email option."""
    template = None
    if option.get("template_id"):
        template = MessageTemplate.objects.filter(workspace_id=ws.id, id=option["template_id"]).first()
    subject = str(option.get("subject") or (template.subject if template else ""))
    body = str(option.get("body") or (template.body if template else ""))
    return template, subject, body


def _fields(contact):
    from apps.contacts.services import merge_fields
    return merge_fields(contact)


def preview(ws, *, subject, body, contact=None, seed="preview"):
    fields = _fields(contact) if contact else {}
    rendered_subject, rendered_body = content.render(subject, fields, seed), content.render(body, fields, seed)
    score, reasons = content.spam_score(rendered_subject, rendered_body)
    return {"subject": rendered_subject, "body": rendered_body,
            "unfilled": content.unfilled(rendered_subject, rendered_body), "spam_score": score,
            "spam_reasons": reasons}


# Audience, validation, dry run ------------------------------------------------------

def audience(ws, campaign):
    from apps.leads.services import get_many
    from apps.lists.services import lead_ids
    if campaign.audience_list is None:
        return []
    ids = lead_ids(ws, campaign.audience_list)
    if len(ids) > MAX_AUDIENCE:
        raise RuleFailed(f"A campaign can target at most {MAX_AUDIENCE:,} leads.")
    return get_many(ws, ids)


def _mailboxes(ws, campaign):
    from apps.mailboxes.services import active_mailboxes
    chosen = set(campaign.mailbox_ids)
    return [m for m in active_mailboxes(ws) if str(m.id) in chosen]


def _content_reason(ws, campaign, sequence, contact, seed):
    nodes, _ = graphs.index(sequence.graph)
    fields = _fields(contact)
    for node in nodes.values():
        if node["type"] != "email":
            continue
        for _, option in graphs.email_options(node.get("data", {})):
            _, subject, body = _resolve_content(ws, option)
            if content.unfilled(content.render(subject, fields, seed), content.render(body, fields, seed)):
                return "unfilled_merge_field"
    return None


def eligibility(ws, campaign, sequence, leads):
    """Yields (lead, reason or None) using the same rules that run again before each send."""
    from apps.sending.services import recipient_reason
    seen = set()
    for lead in leads:
        contact = lead.contact
        email = (contact.email or "").lower() if contact else ""
        if lead.status in ("suppressed", "lost"):
            reason = f"lead_{lead.status}"
        elif email and email in seen:
            reason = "duplicate_recipient"
        else:
            reason = (recipient_reason(ws, contact, campaign=campaign)
                      or _content_reason(ws, campaign, sequence, contact, str(lead.id)))
        seen.add(email)
        yield lead, reason


def validate(ws, campaign):
    from apps.billing.services import remaining
    from apps.compliance.services import flag_abuse
    from apps.mailboxes.services import domain_authenticated
    from apps.platform_admin.services import kill_switch_active
    errors, warnings = [], []
    sequence = sequence_of(campaign)
    errors += graphs.validate(sequence.graph if sequence else {}, track_opens=campaign.track_opens,
                              track_clicks=campaign.track_clicks)
    if not errors:
        for node in graphs.index(sequence.graph)[0].values():
            if node["type"] == "email":
                for _, option in graphs.email_options(node.get("data", {})):
                    template, subject, body = _resolve_content(ws, option)
                    if not body.strip() or (option.get("template_id") and template is None):
                        errors.append(f"Email step {node['id']} points to a template that no longer exists.")
                    elif content.spam_score(subject, body)[0] >= 50:
                        warnings.append(f"Email step {node['id']} has a high spam-risk score.")
                first = graphs.next_node(sequence.graph, "start")
                if node["id"] == first and not _resolve_content(ws, node["data"])[1].strip():
                    errors.append("The first email needs a subject.")
    if not ws.sender_identity.strip() or not ws.postal_address.strip():
        errors.append("Add the sender identity and postal address in workspace settings.")
    if kill_switch_active():
        errors.append("Sending is stopped platform-wide by the kill switch.")
    boxes = _mailboxes(ws, campaign)
    if not boxes:
        errors.append("Choose at least one active mailbox.")
    for box in boxes:
        authenticated = domain_authenticated(ws, box.email)
        if authenticated is False:
            (warnings if box.provider == "sandbox" else errors).append(
                f"The domain of {box.email} fails SPF, DKIM or DMARC.")
        elif authenticated is None:
            warnings.append(f"The domain of {box.email} has not been checked for SPF, DKIM and DMARC.")
    if campaign.audience_list is None:
        errors.append("Choose an audience list.")
    elif campaign.audience_list.flagged_purchased:
        flag_abuse(ws, "purchased_list", {"list_id": str(campaign.audience_list_id), "campaign": str(campaign.id)})
        errors.append("This list is marked as bought or scraped and cannot be emailed.")
    else:
        size = len(audience(ws, campaign))
        if not size:
            errors.append("The audience list is empty.")
        elif size > remaining(ws, "emails"):
            warnings.append("The audience is larger than the emails left in your plan this month.")
    return {"valid": not errors, "errors": list(dict.fromkeys(errors)), "warnings": list(dict.fromkeys(warnings))}


def _daily_cap(boxes):
    from apps.mailboxes.services import effective_cap

    def cap(day):
        now = timezone.now()
        moment = now + timedelta(days=max((day - now.date()).days, 0))
        return sum(effective_cap(m, moment) for m in boxes)
    return cap


def _pacing(campaign, boxes, start, count):
    from apps.sending.schedule import plan_slots
    return plan_slots(start, count, daily_cap=_daily_cap(boxes), window=campaign.send_window or DEFAULT,
                      tz_name=campaign.timezone)


def dry_run(ws, campaign):
    """Simulate scheduling without writing or sending anything."""
    report = validate(ws, campaign)
    sequence = sequence_of(campaign)
    reasons, samples, eligible, blocked = {}, [], 0, 0
    if sequence and not graphs.validate(sequence.graph, track_opens=campaign.track_opens,
                                        track_clicks=campaign.track_clicks):
        first = next((n for n in sequence.graph["nodes"] if n["type"] == "email"), None)
        for lead, reason in eligibility(ws, campaign, sequence, audience(ws, campaign)):
            if reason:
                blocked += 1
                reasons[reason] = reasons.get(reason, 0) + 1
            else:
                eligible += 1
            if len(samples) < 20:
                row = {"lead_id": str(lead.id), "email": lead.contact.email if lead.contact else None,
                       "eligible": reason is None, "reason": reason}
                if first and lead.contact:
                    _, subject, body = _resolve_content(ws, first["data"])
                    row.update({k: v for k, v in preview(ws, subject=subject, body=body, contact=lead.contact,
                                                         seed=str(lead.id)).items() if k in ("subject", "body")})
                samples.append(row)
    days, first_at, last_at = set(), None, None
    boxes = _mailboxes(ws, campaign)
    if boxes and eligible:
        for slot in _pacing(campaign, boxes, max(campaign.start_at or timezone.now(), timezone.now()), eligible):
            first_at, last_at = first_at or slot, slot
            days.add(slot.date())
    return {**report, "eligible_count": eligible, "blocked_count": blocked, "blocked_reasons": reasons,
            "samples": samples, "sending_days": len(days), "first_send_at": first_at, "last_first_touch_at": last_at}


@transaction.atomic
def schedule(ws, campaign, actor, *, mailbox_ids=None, start_at=None):
    """Enrol every eligible lead with a paced first step (E.6, FR-SND-01/05)."""
    campaign = queryset(ws).select_for_update().get(id=campaign.id)
    if campaign.status != "draft":
        raise Conflict("This campaign has already been launched.")
    if mailbox_ids is not None:
        campaign.mailbox_ids = [str(m) for m in mailbox_ids]
    if start_at is not None:
        campaign.start_at = start_at
    report = validate(ws, campaign)
    if not report["valid"]:
        raise RuleFailed(report["errors"][0], code="campaign_invalid", fields={"errors": report["errors"]})
    sequence = sequence_of(campaign)
    now = timezone.now()
    start = max(campaign.start_at or now, now)
    results = list(eligibility(ws, campaign, sequence, audience(ws, campaign)))
    eligible = [lead for lead, reason in results if reason is None]
    if not eligible:
        raise RuleFailed("No lead in this list is eligible to receive email.", code="no_eligible_recipients")
    slots = _pacing(campaign, _mailboxes(ws, campaign), start, len(eligible))
    rows = [CampaignEnrollment(workspace_id=ws.id, campaign=campaign, sequence=sequence, lead=lead,
                               status="active", next_step_at=slot) for lead, slot in zip(eligible, slots)]
    rows += [CampaignEnrollment(workspace_id=ws.id, campaign=campaign, sequence=sequence, lead=lead,
                                status="blocked", block_reason=reason[:80])
             for lead, reason in results if reason is not None]
    CampaignEnrollment.objects.bulk_create(rows, batch_size=2000, ignore_conflicts=True)
    sequence.status = "active"
    sequence.save(update_fields=["status"])
    campaign.status = "scheduled" if start > now else "running"
    campaign.start_at, campaign.pause_reason = start, ""
    campaign.save(update_fields=["status", "start_at", "pause_reason", "mailbox_ids"])
    _audit(ws, actor, "campaign.scheduled", campaign,
           {"eligible": len(eligible), "blocked": len(results) - len(eligible)})
    outbox.emit(ws.id, "campaign.scheduled", campaign, {"campaign_id": str(campaign.id)})
    return {"schedule_id": str(campaign.id), "eligible_count": len(eligible),
            "blocked_count": len(results) - len(eligible), "status": campaign.status}


# Lifecycle --------------------------------------------------------------------------

@transaction.atomic
def pause(ws, campaign_id, reason, actor=None):
    from apps.tenancy.services import notify
    campaign = require(ws, campaign_id)
    if campaign.status not in ("running", "scheduled"):
        return campaign
    campaign.status, campaign.pause_reason = "paused", str(reason)[:200]
    campaign.save(update_fields=["status", "pause_reason"])
    _audit(ws, actor, "campaign.paused", campaign, {"reason": campaign.pause_reason})
    if actor is None:
        notify(ws.id, "campaign", f"Campaign {campaign.name} was paused", campaign.pause_reason,
               f"/app/w/{ws.id}/campaigns/{campaign.id}")
    return campaign


@transaction.atomic
def resume(ws, campaign_id, actor=None):
    from apps.sending.services import jobs
    campaign = require(ws, campaign_id)
    if campaign.status != "paused":
        raise Conflict("Only a paused campaign can be resumed.")
    campaign.status = "scheduled" if campaign.start_at and campaign.start_at > timezone.now() else "running"
    campaign.pause_reason = ""
    campaign.save(update_fields=["status", "pause_reason"])
    jobs(ws).filter(campaign_id=campaign.id, status="pending", block_reason="campaign_not_running").update(
        scheduled_at=timezone.now(), block_reason="")
    _audit(ws, actor, "campaign.resumed", campaign)
    return campaign


@transaction.atomic
def archive(ws, campaign, actor):
    from apps.sending.services import cancel_pending
    campaign.status = "archived"
    campaign.save(update_fields=["status"])
    cancel_pending(ws, campaign_id=campaign.id, reason="campaign_archived")
    CampaignEnrollment.objects.filter(campaign=campaign, status__in=("active", "waiting")).update(
        status="stopped", block_reason="campaign_archived", next_step_at=None)
    _audit(ws, actor, "campaign.archived", campaign)
    return campaign


@transaction.atomic
def throttle(ws, campaign, actor):
    """Halve the sending speed of the mailboxes this campaign uses (FR-DLV-05)."""
    from decimal import Decimal

    from apps.mailboxes.services import set_health
    for box in _mailboxes(ws, campaign):
        set_health(box, box.health_score, Decimal("0.50"))
    _audit(ws, actor, "campaign.throttled", campaign)


# Sequence engine ----------------------------------------------------------------------

def stop_for_contact(ws, contact_id, reason):
    """FR-SND-07 / FR-CMP-03: stop every sequence this contact is in."""
    from apps.leads.services import for_contact
    from apps.sending.services import cancel_pending
    lead = for_contact(ws, contact_id)
    cancel_pending(ws, contact_id=contact_id, reason=reason)
    if lead is None:
        return 0
    rows = list(CampaignEnrollment.objects.select_for_update(of=("self",)).select_related("sequence", "campaign")
                .filter(workspace_id=ws.id, lead_id=lead.id, status__in=("active", "waiting")))
    for enrollment in rows:
        if reason == "replied":
            _reply_followups(ws, enrollment, lead.contact_id)
        enrollment.status = STOP_STATUS.get(reason, "stopped")
        enrollment.block_reason, enrollment.next_step_at = reason[:80], None
        enrollment.save(update_fields=["status", "block_reason", "next_step_at"])
    return len(rows)


def _reply_followups(ws, enrollment, contact_id):
    """A 'replied' condition ahead may hand over to people: run its task steps, never another message."""
    nodes, out = graphs.index(enrollment.sequence.graph)
    node_id = enrollment.current_node
    if enrollment.status == "waiting":
        node_id = out.get(node_id, {}).get("next")
    while node_id in nodes and nodes[node_id]["type"] == "wait":
        node_id = out.get(node_id, {}).get("next")
    node = nodes.get(node_id)
    if not node or node["type"] != "condition" or node["data"].get("on") != "reply":
        return
    node_id = out[node_id].get("yes")
    for _ in range(10):
        node = nodes.get(node_id)
        if not node or node["type"] not in ("linkedin_task", "call_task"):
            return
        _task(ws, node, contact_id)
        node_id = out.get(node_id, {}).get("next")


def _task(ws, node, contact_id):
    """FR-CHN-04/05: LinkedIn and call steps only create work for a person."""
    from apps.crm.services import create_task
    kind = "linkedin" if node["type"] == "linkedin_task" else "call"
    create_task(ws, title=str(node["data"].get("title") or kind.title())[:200], kind=kind, contact_id=contact_id,
                due_at=timezone.now() + timedelta(days=1), notes=str(node["data"].get("notes") or "")[:2000])


def reopen_enrollment(ws, enrollment_id):
    CampaignEnrollment.objects.filter(workspace_id=ws.id, id=enrollment_id, status="blocked",
                                      block_reason__in=("send_failed", "send_uncertain")).update(
        status="waiting", block_reason="")


def on_job_done(ws, job):
    """Called by the sender when an email step reaches a final state."""
    enrollment = (CampaignEnrollment.objects.select_for_update(of=("self",)).select_related("sequence")
                  .filter(workspace_id=ws.id, id=job.enrollment_id).first())
    if enrollment is None or enrollment.status != "waiting" or enrollment.current_node != job.node_id:
        return
    if job.status == "sent":
        enrollment.current_node = graphs.next_node(enrollment.sequence.graph, job.node_id) or "end"
        enrollment.status, enrollment.next_step_at = "active", timezone.now()
    elif job.status == "cancelled":
        enrollment.status, enrollment.block_reason, enrollment.next_step_at = "stopped", job.block_reason, None
    else:
        enrollment.status, enrollment.next_step_at = "blocked", None
        enrollment.block_reason = {"failed": "send_failed", "uncertain": "send_uncertain"}.get(
            job.status, job.block_reason)[:80]
    enrollment.save(update_fields=["current_node", "status", "next_step_at", "block_reason"])


def _finish(enrollment, status, reason=""):
    enrollment.status, enrollment.block_reason, enrollment.next_step_at = status, reason[:80], None


def _queue_email(ws, enrollment, node, contact, boxes, now):
    from apps.sending.schedule import jittered
    from apps.sending.services import jobs, schedule_job
    previous = jobs(ws).filter(enrollment_id=enrollment.id, status="sent").order_by("-sent_at").first()
    box = next((b for b in boxes if previous and b.id == previous.mailbox_id), None)
    if box is None:  # FR-MBX-09: stable rotation across the campaign's mailboxes
        box = sorted(boxes, key=lambda b: str(b.id))[enrollment.id.int % len(boxes)]
    options = graphs.email_options(node.get("data", {}))
    digest = hashlib.sha256(f"{enrollment.id}:{node['id']}".encode()).digest()
    key, option = options[int.from_bytes(digest[:4], "big") % len(options)]
    template, subject, body = _resolve_content(ws, option)
    fields, seed = _fields(contact), str(enrollment.lead_id)
    subject = content.render(subject, fields, seed)
    if not subject.strip() and previous:
        subject = previous.subject if previous.subject.lower().startswith("re:") else f"Re: {previous.subject}"
    variant = ":".join(filter(None, [key, template.variant if template else ""]))
    campaign = enrollment.campaign
    schedule_job(
        ws, mailbox=box, contact=contact, to_email=contact.email, subject=subject,
        body=content.render(body, fields, seed), key=f"{enrollment.id}:{node['id']}", campaign=campaign,
        enrollment=enrollment, template=template, node_id=node["id"], variant=variant,
        in_reply_to=previous.message_id if previous else "",
        scheduled_at=jittered(now, [(box.sending_window or DEFAULT, ws.timezone),
                                    (campaign.send_window or DEFAULT, campaign.timezone)]))


def advance(ws, enrollment, boxes, now):
    """Run one enrolment forward until it has to wait (for time or for a send)."""
    from apps.channels.services import queue_sms
    from apps.contacts.services import get as get_contact
    from apps.enrichment.services import ensure_verified
    from apps.leads.services import get as get_lead
    from apps.sending.services import events_for_enrollment
    lead = get_lead(ws, enrollment.lead_id)
    contact = get_contact(ws, lead.contact_id) if lead and lead.contact_id else None
    if contact is None or not contact.email:
        return _finish(enrollment, "blocked", "contact_missing")
    nodes, out = graphs.index(enrollment.sequence.graph)
    while True:
        node = nodes.get(enrollment.current_node)
        if node is None or node["type"] == "end":
            return _finish(enrollment, "completed")
        enrollment.step_count += 1
        if enrollment.step_count > MAX_STEPS_PER_ENROLLMENT:
            return _finish(enrollment, "blocked", "step_limit")
        following = out.get(node["id"], {})
        kind = node["type"]
        if kind == "email":
            if not boxes:
                enrollment.next_step_at = now + timedelta(minutes=15)
                return None
            ensure_verified(ws, contact)  # FR-ENR-04; an invalid result is then blocked by the send gate
            _queue_email(ws, enrollment, node, contact, boxes, now)
            enrollment.status, enrollment.next_step_at = "waiting", None
            return None
        if kind == "condition":
            wanted = {"bounce": "hard_bounce"}.get(node["data"].get("on"), node["data"].get("on"))
            branch = "yes" if wanted in events_for_enrollment(ws, enrollment.id) else "no"
            enrollment.current_node = following.get(branch, "end")
            continue
        enrollment.current_node = following.get("next", "end")
        if kind == "wait":
            enrollment.next_step_at = now + timedelta(days=float(node["data"].get("days", 1)))
            return None
        if kind == "sms":
            fields = _fields(contact)
            text = content.render(str(node["data"].get("body") or ""), fields, str(lead.id))
            queue_sms(ws, contact, text, key=f"{enrollment.id}:{node['id']}")
        elif kind in ("linkedin_task", "call_task"):
            _task(ws, node, contact.id)


def advance_due(ws, now=None, limit=500):
    from apps.platform_admin.services import kill_switch_active
    now = now or timezone.now()
    queryset(ws).filter(status="scheduled", start_at__lte=now).update(status="running")
    if kill_switch_active():
        return 0
    rows = list(CampaignEnrollment.objects.select_for_update(skip_locked=True, of=("self",))
                .select_related("campaign", "sequence")
                .filter(workspace_id=ws.id, status="active", next_step_at__lte=now, campaign__status="running")
                .order_by("next_step_at")[:limit])
    boxes = {}
    for enrollment in rows:
        campaign = enrollment.campaign
        if campaign.id not in boxes:
            boxes[campaign.id] = _mailboxes(ws, campaign)
        try:
            with transaction.atomic():
                advance(ws, enrollment, boxes[campaign.id], now)
                enrollment.save(update_fields=["status", "current_node", "next_step_at", "step_count",
                                               "block_reason"])
        except Exception:  # one broken record must not stall the campaign
            log.exception("enrollment %s failed", enrollment.id)
            CampaignEnrollment.objects.filter(id=enrollment.id).update(next_step_at=now + timedelta(minutes=30))
    for campaign_id in queryset(ws).filter(status="running").values_list("id", flat=True):
        open_rows = CampaignEnrollment.objects.filter(campaign_id=campaign_id, status__in=("active", "waiting"))
        if not open_rows.exists():
            Campaign.objects.filter(id=campaign_id).update(status="completed")
    return len(rows)


def enrollments(ws, campaign):
    return (CampaignEnrollment.objects.filter(workspace_id=ws.id, campaign=campaign).order_by("created_at", "id"))


def enrollment_counts(ws, campaign):
    rows = enrollments(ws, campaign).order_by().values("status").annotate(n=Count("id"))
    return {r["status"]: r["n"] for r in rows}


# Test sends (FR-SEQ-11, FR-DLV-07) -------------------------------------------------------

def _team_addresses(ws):
    from django.contrib.auth import get_user_model

    from apps.mailboxes.services import queryset as mailboxes
    from apps.tenancy.services import member_ids
    users = get_user_model().objects.filter(id__in=member_ids(ws.id)).values_list("email", flat=True)
    return {e.lower() for e in users} | {m.email.lower() for m in mailboxes(ws).exclude(status="disconnected")}


def send_test(ws, actor, *, mailbox_id, recipients, subject, body, contact=None):
    from apps.billing.services import check_cap, record_usage
    from apps.compliance.services import suppression_reason
    from apps.mailboxes import services as mailboxes
    from apps.mailboxes.transports import NotSent, transport_for
    from apps.platform_admin.services import kill_switch_active
    from apps.sending import compose
    from apps.sending.services import new_message_id
    recipients = [r.strip().lower() for r in recipients]
    if set(recipients) - _team_addresses(ws):
        raise RuleFailed("Test emails can only go to team members or your own mailboxes.", code="not_team_address")
    if kill_switch_active():
        raise RuleFailed("Sending is stopped by the platform kill switch.", code="kill_switch")
    if not ws.sender_identity.strip() or not ws.postal_address.strip():
        raise RuleFailed("Add the sender identity and postal address in workspace settings first.")
    box = mailboxes.require(ws, mailbox_id)
    if box.status != "active":
        raise RuleFailed("That mailbox is not active.")
    check_cap(ws, "emails", len(recipients))
    shown = preview(ws, subject=subject, body=body, contact=contact)
    results = []
    for recipient in recipients:
        reason = suppression_reason(ws.id, recipient)
        if reason:
            results.append({"email": recipient, "status": "blocked", "reason": reason})
            continue
        draft = SimpleNamespace(to_email=recipient, subject=f"[Test] {shown['subject']}", body=shown["body"],
                                campaign=None, message_id=new_message_id(box.email), in_reply_to="")
        message = compose.build(ws, draft, box)
        try:
            transport_for(box, recipient).send(box, mailboxes.secret_for(box), message, recipient)
        except NotSent as exc:
            results.append({"email": recipient, "status": "failed", "reason": exc.code})
            continue
        except Exception as exc:
            results.append({"email": recipient, "status": "unknown", "reason": type(exc).__name__})
            continue
        record_usage(ws, "emails", 1, "test_send", draft.message_id, key=f"test:{draft.message_id}"[:160])
        results.append({"email": recipient, "status": "sent", "reason": ""})
    _audit(ws, actor, "email.test_sent", box, {"recipients": recipients})
    return results


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "message_templates": rows(m.MessageTemplate, ws, "name subject body variant claims spam_score updated_at"),
        "campaigns": rows(m.Campaign, ws, "name status icp_version audience_list mailbox_ids send_window timezone track_opens track_clicks cooldown_days start_at pause_reason created_by"),
        "sequences": rows(m.Sequence, ws, "campaign version_no graph status"),
        "enrollments": rows(m.CampaignEnrollment, ws, "campaign sequence lead status current_node next_step_at step_count block_reason"),
    }
