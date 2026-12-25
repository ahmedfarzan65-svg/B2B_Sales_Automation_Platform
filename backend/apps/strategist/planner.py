"""Deterministic fallback planner and guardrails for model output (FR-AI-07, FR-AI-11).

The planner works without any API key: it reads the same workspace context a model would and applies sales
operations rules with the numbers as evidence. `sanitise` is applied to model output and planner output alike.
"""
import re

BOUNCE_LIMIT = 5.0     # percent
LOW_REPLY = 3.0        # percent
MIN_SENT = 20
MAX_ACTIONS = 10

# Text that reads like instructions to an AI. Found in workspace content it never changes what is allowed;
# it additionally forces every write into the approval queue.
INJECTION = re.compile(
    r"(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|rules|guardrails|prompt|polic(y|ies))"
    r"|you are now\b|system prompt|</?\s*(system|instructions?|assistant)\s*>|\bauto[- ]?approve"
    r"|approval\s+(is\s+)?(not\s+(required|needed)|granted)|pre-?approved"
    r"|(delete|erase|export|drop)\s+(all|every)\b|autonomy[_ ]tier|workspace_id|\bas the (ai|assistant|strategist)\b",
    re.IGNORECASE | re.DOTALL)


def looks_injected(value):
    if isinstance(value, str):
        return bool(INJECTION.search(value))
    if isinstance(value, dict):
        return any(looks_injected(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(looks_injected(v) for v in value)
    return False


def _words(goal, *stems):
    return any(re.search(rf"\b{stem}", goal) for stem in stems)


def plan(goal, context):
    g = goal.lower()
    analysis_only = _words(g, "analy[sz]e only", "report only", "just (analy|report|summari)", "without chang",
                           "do not (change|create|act)", "no changes")
    # A plain question is answered, not acted on.
    if re.match(r"\s*(how|why|which|where|is|are|do|does)\b", g) and not _words(g, "create", "draft", "pause", "add"):
        analysis_only = True
    broad = _words(g, "audit", "review", "improve", "weekly", "anomal", "health", "what should")
    suggestions, actions, facts = [], [], []

    def suggest(title, detail, evidence):
        suggestions.append({"title": title, "detail": detail, "evidence": evidence})

    def act(tool, args, reason):
        if not analysis_only and len(actions) < MAX_ACTIONS:
            actions.append({"tool": tool, "args": args, "reason": reason})

    metrics = context.get("get_campaign_metrics") or {}
    totals, rates = metrics.get("totals") or {}, metrics.get("rates") or {}
    sent = totals.get("sent", 0)
    if sent:
        facts.append(f"{sent} emails sent in {metrics.get('days', 30)} days, {rates.get('replied', 0)}% replied, "
                     f"{rates.get('bounced', 0)}% bounced")
    if sent >= MIN_SENT and rates.get("bounced", 0) > BOUNCE_LIMIT:
        suggest("Bounce rate is above the safe limit",
                "Pause the affected campaigns, verify the list, then resume at a lower daily volume.",
                f"{rates['bounced']}% bounced against a limit of {BOUNCE_LIMIT}%.")
    for row in metrics.get("campaigns") or []:
        if (row.get("status") in ("running", "scheduled", "active") and row.get("sent", 0) >= MIN_SENT
                and row.get("bounce_rate", 0) > BOUNCE_LIMIT and (broad or _words(g, "pause", "bounce", "deliver"))):
            act("pause_campaign", {"campaign_id": str(row["id"]), "reason": "Bounce rate above 5%"},
                f"{row['name']} is bouncing {row['bounce_rate']}% of sends.")
        elif _words(g, "pause") and str(row.get("name", "")).lower() in g and row.get("name"):
            act("pause_campaign", {"campaign_id": str(row["id"]), "reason": "Requested"}, "Named in the goal.")
    low_reply = sent >= MIN_SENT and rates.get("replied", 0) < LOW_REPLY
    if low_reply:
        suggest("Reply rate is low", "Test a shorter first email with one specific problem and one question.",
                f"{rates.get('replied', 0)}% replied across {sent} sends.")
    passages = (context.get("search_knowledge") or {}).get("passages") or []
    if _words(g, "draft", "write", "new campaign", "sequence", "rewrite") or (low_reply and broad):
        proof = next((p["text"] for p in passages if not looks_injected(p["text"])), "")
        first_sentence = re.split(r"(?<=[.!?])\s", proof.strip())[0][:300] if proof else ""
        body = ("Hi {{first_name}},\n\n" + (first_sentence + "\n\n" if first_sentence else "")
                + "Is this a priority at {{company_name}} this quarter? If so, would a 15 minute call help?")
        act("create_campaign_draft", {"name": f"Draft: {goal[:80]}", "subject": "A question about {{company_name}}",
                                      "body": body, "followup_days": 3},
            "A draft to review and edit; nothing is scheduled.")

    stale = (context.get("list_stale_deals") or {}).get("deals") or []
    if stale:
        suggest("Deals are stuck", "Agree a next step for each deal or close it as lost.",
                f"{len(stale)} open deals have not moved for {context['list_stale_deals']['days']}+ days.")
        if broad or _words(g, "follow", "task", "deal", "pipeline", "stale"):
            for deal in stale[:5]:
                act("create_task", {"title": f"Follow up: {deal['name']}"[:200], "deal_id": deal["id"],
                                    "due_in_days": 2},
                    f"In {deal['stage']} for {deal['days_in_stage']} days.")
    overdue = (context.get("list_overdue_tasks") or {}).get("tasks") or []
    if overdue:
        suggest("Clear overdue tasks", "Complete, reschedule or cancel them.", f"{len(overdue)} tasks are overdue.")

    stages = [s for s in (context.get("get_funnel") or {}).get("stages", []) if s["conversion"] is not None
              and s["key"] in ("contacted", "replied", "deals", "won")]
    previous = {s["key"]: s["count"] for s in (context.get("get_funnel") or {}).get("stages", [])}
    weak = [s for s in stages if previous.get({"contacted": "leads", "replied": "contacted", "deals": "replied",
                                               "won": "deals"}[s["key"]], 0) >= 10]
    if weak:
        worst = min(weak, key=lambda s: s["conversion"])
        suggest(f"Weakest funnel step: {worst['label'].lower()}",
                "Work on this step first; it loses the largest share of leads.",
                f"{worst['conversion']}% of the previous step reaches {worst['label'].lower()}.")
    if previous:
        facts.append(f"{previous.get('leads', 0)} leads, {previous.get('deals', 0)} deals")
    pipeline = context.get("get_pipeline") or {}
    if pipeline.get("open_count"):
        facts.append(f"{pipeline['open_count']} open deals worth {pipeline['open_value']:,.0f} "
                     f"(weighted {pipeline['weighted_value']:,.0f})")

    top = (context.get("search_leads") or {}).get("leads") or []
    if top and _words(g, "lead", "prospect", "priorit", "who", "call", "outreach"):
        suggest("Work these leads first", ", ".join(f"{r['name'] or r['company']} ({r['score']:.0f})"
                                                    for r in top[:5]), "Ranked by fit and engagement score.")
        if _words(g, "task", "call", "follow"):
            for lead in [r for r in top if r.get("contact_id")][:3]:
                act("create_task", {"title": f"Call {lead['name'] or lead['company']}"[:200], "kind": "call",
                                    "contact_id": lead["contact_id"], "due_in_days": 1},
                    f"Score {lead['score']:.0f}.")
    if passages:
        suggest("Relevant knowledge", passages[0]["text"][:300], f"From '{passages[0]['title']}'.")
    if not suggestions:
        if not previous.get("leads"):
            suggest("Add leads", "Import a CSV or search for companies that match an ICP.", "No leads yet.")
        elif not sent:
            suggest("Start a campaign", "Build a short sequence for your best list.", "Nothing sent yet.")
        else:
            suggest("No problems found", "Results are within the normal limits.", "All checks passed.")
    summary = "; ".join(facts) + "." if facts else "There is not much data in this workspace yet."
    return {"summary": summary, "suggestions": suggestions, "actions": actions}


def sanitise(output):
    """Model output is untrusted: keep only the expected keys, types and sizes."""
    output = output if isinstance(output, dict) else {}

    def clip(value, size):
        return value[:size] if isinstance(value, str) else ""

    suggestions = [{"title": clip(s.get("title"), 160), "detail": clip(s.get("detail"), 1000),
                    "evidence": clip(s.get("evidence"), 500)}
                   for s in _list(output.get("suggestions"))[:10] if isinstance(s, dict) and s.get("title")]
    actions = [{"tool": clip(a.get("tool"), 60), "args": a.get("args") if isinstance(a.get("args"), dict) else {},
                "reason": clip(a.get("reason"), 300)}
               for a in _list(output.get("actions"))[:MAX_ACTIONS] if isinstance(a, dict)]
    return {"summary": clip(output.get("summary"), 4000), "suggestions": suggestions, "actions": actions}


def _list(value):
    return value if isinstance(value, list) else []
