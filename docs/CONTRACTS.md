# Engineering contracts (frozen by the Lead Architect)

Blueprint text: `backend/var/blueprint.txt` (grep it; page markers `=== page N ===`). Requirement IDs
(FR-*, NFR-*) from section 17/18 must be named in module docstrings and covered by tests.

## Run things (Git Bash, from `backend/`)
    export PYTHONUTF8=1
    .venv/Scripts/python scripts/devdb.py start          # PostgreSQL on 127.0.0.1:54329 (already running)
    TEST_DB_SUFFIX=<you> PF_URL_APPS=accounts,tenancy,<your apps> .venv/Scripts/python -m pytest -q apps/<app>
Add packages with `uv pip install --python .venv <pkg>` and list them for the lead. Always pass
`encoding="utf-8"` when reading/writing files from Python on Windows.

## Ownership rules
* Edit only files inside the app folders assigned to you. Never edit `shared/`, `config/`, another app, or git.
* Models already exist in your `models.py`. Field additions in your own apps are allowed (run
  `manage.py makemigrations <app>`); do not add new models (RLS is applied from the model registry).
  If you need a change outside your folders, report it instead of making it.
* Cross-module access goes through `apps.<x>.services` only — never import another app's `models`
  (NFR-MNT-01; a test enforces this). ForeignKeys already use string references.

## Conventions
* Files per app: `services.py` (domain rules), `serializers.py`, `views.py`, `urls.py`
  (`urlpatterns` global, `workspace_urlpatterns` under `/api/v1/workspaces/<uuid:workspace_id>/`),
  `handlers.py` (outbox handlers with `shared.outbox.on`, jobs with `shared.scheduler.every_tick|hourly`),
  `tests/test_*.py` (with `tests/__init__.py`).
* No trailing slashes in URLs. Envelope, errors, pagination are automatic (`shared/api.py`,
  `shared/errors.py`). Raise `Invalid(400) Forbidden NotFound Conflict RuleFailed(422) ProviderUnavailable`.
* Views: `WorkspaceAPIView` / `WorkspaceViewSet` with permission codes from `shared/permissions.py`
  (deny by default). Related ids in serializers: `WorkspaceModelSerializer` / `ScopedPrimaryKey`.
* Every list is paginated (`shared.api.page`) and supports `q`, filters and `ordering` where useful.
  Avoid N+1 (select_related / annotate). Cache expensive aggregates with `shared.cache.remember` and
  `invalidate` on write.
* Annotate request bodies with `drf_spectacular.utils.extend_schema(request=...)` so OpenAPI is right.
* Writes that matter: `apps.audit.services.record(workspace, actor, "noun.verb", obj, metadata, request)`.
  Side effects: `shared.outbox.emit(workspace_id, event, instance, payload)` in the same transaction.
* External content (web pages, email, CSV, LLM output) is untrusted data: validate, never execute.
  Outbound HTTP to user-supplied URLs only through `shared/safehttp.py`.
* Real providers (Apollo, Hunter, PDL, Google, Microsoft, Twilio, Anthropic, OpenAI) get real HTTP
  adapters behind an interface plus a deterministic sandbox/mock used when no credential exists.
  Sandbox data must be clearly labelled as sandbox in results and provenance.
* Live email only when `settings.EMAIL_LIVE_SENDING` and recipient in `EMAIL_ALLOWLIST` (an empty list allows nobody);
  otherwise the sandbox transport records the message as sent.

## Existing services (use them)
* audit.services: record, query
* billing.services: limit, used, remaining, check_cap(ws, meter, qty), lock_meter, record_usage(ws, meter,
  qty, source_type, source_id, key), usage_summary. Meters: emails, enrichment_usd, ai_tokens
* compliance.services: suppression_reason(ws_id, email), is_suppressed, suppress(ws, email, reason, source,
  actor) [emits contact.suppressed], unsuppress, suppress_globally, unsubscribe_token/read_unsubscribe_token
* tenancy.services: get_workspace, role_of, require_member(ws, user_id), member_ids(ws_id, perm),
  notify(ws_id, kind, title, body, link, user_id)
* platform_admin.services: kill_switch_active(), set_kill_switch, kill_switch_state, feature_enabled(ws, key),
  alert(ws_id, source, message), is_staff(user)
* shared: db.workspace_context(ws_id), crypto.encrypt(text, str(ws_id))/decrypt/mask/hash_token/new_token,
  windows.next_in_window(dt, window, tz), ratelimit.hit, csvsafe.cell

## Services each owner MUST provide (exact signatures; `ws` = Workspace instance)
Owner DATA (companies contacts leads lists icp enrichment ai_gateway):
* companies.services.upsert(ws, data: dict, *, provider="manual", confidence=1.0) -> (company, created)
  data keys: name, domain or website_url, industry, employee_count, geography, revenue_band, description, attributes
* companies.services.get(ws, id) -> company|None ; companies.services.search(ws, filters: dict) -> QuerySet
* contacts.services.upsert(ws, data: dict, *, company=None, provider="manual", confidence=1.0) -> (contact, created)
* contacts.services.get(ws, id) -> contact|None ; get_by_email(ws, email) -> contact|None
* contacts.services.merge_fields(contact) -> dict  (first_name,last_name,full_name,job_title,email,company_name,
  industry,geography,company_domain,employee_count)  — the only merge fields templates may use
* leads.services.get(ws, id) ; get_many(ws, ids) -> list (select_related contact, company) ;
  for_contact(ws, contact_id) -> lead|None ; set_status(ws, lead_id|lead, status, actor=None) ;
  add_engagement(ws, contact_id, points) (recomputes score) ; status_counts(ws) -> dict ;
  create(ws, *, contact=None, company=None, icp_version=None, source="manual", actor=None) -> (lead, created)
* lists.services.get(ws, id) -> list|None ; lead_ids(ws, lead_list) -> [uuid] (static or dynamic)
* icp.services.get_version(ws, id) ; list_icps(ws) -> [ {id,name,status,current_version_id} ]
* enrichment.services.get_credential(ws, provider) -> (secret, config)|None  (vault for data, LLM, twilio keys)
* enrichment.services.stats(ws) -> {cost_per_verified_email, field_coverage, verified, total_spend, by_provider}
* ai_gateway.services.complete(ws, *, purpose, instructions: str, data: str, fallback: callable,
  run_id=None) -> Result(output: dict, provider, model, tokens:int, cost:Decimal)
  `local` provider (default, no key) returns fallback(); anthropic/openai request JSON; data is wrapped as
  untrusted content; token cap via billing meter ai_tokens; every call writes AITrace.

Owner OUTREACH (mailboxes campaigns sending inbox deliverability channels compliance):
* channels.services.has_consent(ws_id, contact_id, channel) ; set_consent(ws, contact, channel, status, source, actor)
* mailboxes.services.health_summary(ws) -> list ; active_mailboxes(ws) -> list
* campaigns.services.list_summaries(ws) -> [ {id,name,status,sent,replied,bounced} ]
* campaigns.services.stop_for_contact(ws, contact_id, reason)
* campaigns.services.create_draft(ws, *, name, audience_list_id=None, steps: list, actor) -> campaign
  steps: [{"type":"email","subject","body"}|{"type":"wait","days"}|{"type":"linkedin_task"|"call_task","title"}]
* campaigns.services.pause(ws, campaign_id, reason, actor) ; resume(ws, campaign_id, actor)
* sending.services.metrics(ws, *, campaign_id=None, since=None) -> {scheduled,sent,delivered,opened,clicked,
  replied,bounced,unsubscribed,complaints}
* sending.services.breakdown(ws, by: "mailbox"|"template"|"campaign"|"variant") -> [ {key,label,sent,replied,bounced} ]
* sending.services.daily_series(ws, days=30) -> [ {date,sent,replied,bounced} ]
* inbox.services.unread_count(ws) ; review_count(ws)
* compliance app already has services.py: add views only (suppression CRUD/CSV import, DSAR, public
  unsubscribe GET/POST /api/v1/public/unsubscribe/<token>, retention job). Do not change existing signatures.
  DSAR export/delete must use contacts.services.export_data(ws, email) -> dict and
  contacts.services.erase(ws, email, actor) -> int (Owner DATA provides these two).

Owner PLATFORM (crm strategist analytics integrations billing platform_admin):
* crm.services.log_activity(ws_id, entity_type, entity_id, activity_type, summary, payload=None, actor=None)
  (entity_type: contact|company|deal; contact activities also appear on the company timeline)
* crm.services.create_task(ws, *, title, kind="todo", contact_id=None, deal_id=None, assignee_id=None,
  due_at=None, notes="") -> task
* crm.services.create_deal(ws, *, company_id, name, value=0, contact_ids=(), stage_id=None, actor=None)
* crm.services.pipeline_summary(ws) -> [ {stage_id,name,count,value,weighted} ]
* billing: add views only (plans, sandbox checkout, GET /plans/usage) — keep existing service signatures.
* integrations: API keys (create returns the key once, format `pf_<workspace_id hex>_<secret>`,
  stored as crypto.hash_token), webhooks (HMAC-SHA256 over "timestamp.body", retries, SSRF-safe),
  subscribes to outbox events lead.created, email.replied, deal.stage_changed.

## Outbox events
contact.suppressed {email, reason} · lead.created {lead_id} · lead.status_changed {lead_id, from, to} ·
email.replied {thread_id, contact_id, label, confidence} · email.bounced {contact_id, hard} ·
deal.stage_changed {deal_id, from, to} · campaign.scheduled {campaign_id}

## Endpoints
Follow blueprint section 7.2 and appendix E paths exactly (workspace-scoped paths sit under
`/api/v1/workspaces/{workspace_id}/`). Add CRUD/list endpoints every screen in section 5.3 needs.

## UI contract
* React + TS + Vite in `frontend/`; feature folders `src/features/<name>/`; shared primitives `src/components/ui/`.
* Routes: /login /register /verify-email /forgot-password /reset-password /invite/:token /onboarding
  /app/w/:workspaceId/{overview,icps,companies,contacts,leads,lists,import,enrichment,campaigns,templates,inbox,
  review,pipeline,tasks,deliverability,analytics,strategist,settings/*} and /platform-admin/*.
* Design: an operations desk for sales teams — calm, precise, classic. Cool paper #F6F7F9, surface #FFFFFF,
  ink #142038, muted #5B6577, line #DCE1E9, accent deep teal #0E6A70 (actions/links only), navy sidebar
  #13203A, warning #A86A0F, danger #B42318, success #1D7A4C. Headings "Source Serif 4", UI "IBM Plex Sans"
  (self-hosted @fontsource), tabular numerals for data. Radius: 4px controls, 8px panels; borders over
  shadows. Signature element: the pipeline ribbon (ICP → Leads → Verified → Contacted → Replied → Deals) with
  live counts. FORBIDDEN: neon, gradients, glows, glassmorphism, all-caps eyebrow labels, emoji, card grids
  of identical boxes, decorative animation. Motion only answers user actions (150-200ms), plus one ribbon
  draw on overview load; honour prefers-reduced-motion. WCAG AA, keyboard operable, no horizontal page scroll
  at 1280px, usable at 768px and 375px. Sentence case, plain verbs; every empty state gives the next action.
