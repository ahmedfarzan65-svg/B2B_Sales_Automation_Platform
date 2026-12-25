# Requirement traceability

Audit of the code against the blueprint (`backend/var/blueprint.txt`), 2026-12-25.

**Status values**

- **Done**: the behaviour is in the code and checked here by a test, or by reading the code where the row says "code".
- **Partial**: part of the requirement is absent, or the evidence does not reach the acceptance measure.
- **Missing**: not built.
- **Cannot verify here**: needs external credentials, Docker, Redis, a deployed server, a security scanner or people.

Paths are relative to `backend/apps/` unless they start with another folder. A test name without a file is in that
app's `tests/` folder. "Sandbox" means a local stand-in, not the real provider.

## Workspace, accounts and audit

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-WS-01 | M | Register and verify email before first use | Done | `accounts`; `backend/tests/test_auth.py` (`test_register_verify_login_create_workspace`, `test_unverified_cannot_sign_in`) |
| FR-WS-02 | M | Login/logout, block repeated failures | Done | `test_lockout_after_repeated_failures` |
| FR-WS-03 | M | Several isolated workspaces per user | Done | `tenancy/services.py`; `backend/tests/test_tenancy.py` |
| FR-WS-04 | M | Owner/admin/member/viewer enforced | Done | `shared/permissions.py`; `test_role_matrix`; `tests/test_authorization_matrix.py` |
| FR-WS-05 | M | Invite, remove, change roles | Done | `test_admin_cannot_mint_owner`, `test_last_owner_is_protected`, `test_invitation_accept_gives_role_in_second_workspace` |
| FR-WS-06 | M | Audit actor, action, target, time | Done | `audit/services.py`; `test_audit_written`, `test_user_changes_are_audited`. Personal view preferences (dashboard layout, snooze, marking read) are not audited |
| FR-WS-07 | M | Meter enrichment, email, AI tokens | Done | `billing/services.py`; `test_usage_and_caps`, `test_remote_wraps_untrusted_data_and_meters_tokens` |
| FR-WS-08 | M | Encrypted secret vault, never reveal | Done | `shared/crypto.py`; `test_credentials_are_write_only` |
| FR-WS-09 | S | Password reset by email | Done | `test_password_reset_revokes_sessions` |
| FR-WS-10 | S | Optional 2FA | Done | TOTP in `accounts/services.py`; `test_two_factor_is_optional_then_required_at_sign_in` |
| FR-WS-11 | S | Name, timezone, default send window | Done | `tenancy/views.py`; e2e "fill sender identity and sending window" |
| FR-WS-12 | S | Configurable inactivity expiry | Done | `shared/auth.py`; `test_workspace_idle_timeout_expires_the_session`. The strictest of the user's workspaces applies. Screens that poll (inbox, notifications) count as activity |
| FR-WS-13 | S | Agency switches between client workspaces | Done | `switch-context`; `test_invitation_accept_gives_role_in_second_workspace` |
| FR-WS-14 | C | Owner exports audit log CSV | Done | `tenancy/views.py` (`AuditExport`), permission `audit.export` (code) |

## ICP and company search

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-ICP-01 | M | Website URL, extract public text | Done | `icp/extraction.py`; `test_website_to_editable_icp`, `test_private_addresses_are_rejected` |
| FR-ICP-02 | M | LLM drafts fields with rationale | Done | `icp/services.py`; `test_website_to_editable_icp`. Default model is the local rule-based drafter; a remote LLM is used only when configured |
| FR-ICP-03 | M | Create, edit, view, save | Done | `test_versions_compare_and_validation` |
| FR-ICP-04 | M | Fit score with stored contributions | Done | `icp/scoring.py`; `test_rule_scoring_contributions_and_negatives` |
| FR-ICP-05 | M | Embedding lookalikes from seeds | Partial | `icp/embeddings.py`; `test_score_updates_leads_and_lookalikes`. The default vector is hashed TF-IDF (word overlap), not a semantic embedding. The `fastembed` option is not installed or tested (needs a model download) |
| FR-ICP-06 | M | Firmographic, keyword, location filters | Done | `companies/services.py`; `test_search_filters_and_pagination` |
| FR-ICP-07 | S | Selectable rule-based baseline | Done | `method=rules/embedding`; `backend/apps/enrichment/research.py` |
| FR-ICP-08 | C | Rerun when the website changes | Done | `icp/handlers.py` (hourly); `test_refresh_only_when_site_changes` |

## Records and lists

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-DAT-01 | M | CRUD company/contact/lead, one workspace each | Done | `test_create_upsert_by_domain_and_provenance`, `test_every_tenant_table_forces_row_level_security` |
| FR-DAT-02 | M | CSV import with mapping and preview | Done | `leads/importing.py`; `test_preview_persists_nothing_and_reports_rows` |
| FR-DAT-03 | M | Row-level errors | Done | same test, `test_bad_uploads` |
| FR-DAT-04 | M | Duplicates by email/domain, merge | Done | `test_duplicates_merge_and_export_neutralises_formulas`, `test_merge_keeps_one_lead`, `test_merge_and_cross_tenant` |
| FR-DAT-05 | M | Field provenance | Done | `test_create_upsert_by_domain_and_provenance`, `test_low_confidence_source_does_not_overwrite` |
| FR-DAT-06 | M | Static and dynamic lists | Done | `lists/services.py`; `test_static_and_dynamic_lists` |
| FR-DAT-07 | M | Lead status values | Done | `test_create_status_score_and_bulk` |
| FR-DAT-08 | S | Bulk tag/move/status/delete | Done | `test_validation_bulk_move_and_export` |
| FR-DAT-09 | C | CSV export | Done | `LeadExport`, `ListExport`; `test_validation_bulk_move_and_export` |

## Enrichment

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-ENR-01 | M | Apollo, Hunter, PDL, crawler adapters | Cannot verify here | `enrichment/providers.py`; `test_real_adapters_map_vendor_responses` uses mocked responses. No provider keys, so never called live |
| FR-ENR-02 | M | Waterfall, stop when fields found | Done | `test_waterfall_end_to_end_with_sandbox` (sandbox) |
| FR-ENR-03 | M | Order by hit rate per cost, baselines | Done | `enrichment/ordering.py`; `test_provider_order_learns_and_random_is_seeded` |
| FR-ENR-04 | M | Verify and store status before send | Done | `enrichment/verification.py`, `ensure_verified` called from `campaigns/services.py`; `test_verification_statuses`. Campaign hook: `test_campaign_verifies_an_unchecked_address_before_queueing`. Syntax and MX checks only, no mailbox probe |
| FR-ENR-05 | M | Cost per workspace and run | Done | `test_budget_stop_keeps_the_ledger_of_calls_already_paid` |
| FR-ENR-06 | M | Configurable cache period | Done | `test_cache_makes_the_second_lookup_free` |
| FR-ENR-07 | M | Cost per verified email, coverage, bounce | Done | `enrichment/services.py` (`stats`) (code); `frontend/src/features/enrichment/Quality.tsx` |
| FR-ENR-08 | M | Stop at budget cap and notify | Done | `test_budget_cap_stops_run_and_notifies`, `test_workspace_cap_and_reservation` |
| FR-ENR-09 | S | Backoff and rate limits | Done | `test_retries_then_records_error_without_charging` |
| FR-ENR-10 | S | Quality score | Done | `contacts/services.py` (`quality_score`); shown in run results |
| FR-ENR-11 | C | Public-page crawler | Done | `crawler` adapter, `icp/extraction.py` (robots honoured); `test_robots_block_fails_clearly_but_description_still_works` |

## Mailboxes

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-MBX-01 | M | Google and Microsoft OAuth | Cannot verify here | `mailboxes/services.py`; `test_oauth_flow_with_pkce` (mocked). No client credentials |
| FR-MBX-02 | M | SMTP/IMAP credentials | Cannot verify here | `mailboxes/transports.py`; `test_smtp_transport_outcomes` (mocked). No real server used |
| FR-MBX-03 | M | SPF/DKIM/DMARC pass/fail | Done | `mailboxes/dns.py`; `test_spf_dkim_dmarc_with_tree_walk`, `test_dns_outage_is_unknown_not_fail` (mocked DNS) |
| FR-MBX-04 | M | DNS wizard with records and recheck | Done | `test_domain_wizard_api`; `frontend/src/features/mailboxes/Domains.tsx` |
| FR-MBX-05 | M | Inbound sync, threading headers | Cannot verify here | `test_sync_uses_reader_and_advances_cursor`, `test_threading_stops_sequence_and_is_idempotent` pass with a fake reader; no real IMAP, Gmail or Graph account |
| FR-MBX-06 | M | Daily limit and window | Done | `test_slots_respect_cap_window_weekends_and_partial_first_day` |
| FR-MBX-07 | M | Disconnect and revoke tokens | Done | `test_connect_update_pause_disconnect`. Revocation at the provider not exercised live |
| FR-MBX-08 | M | Mailbox/domain health | Done | `test_health_summary_and_factory_mailbox` |
| FR-MBX-09 | S | Rotate across mailboxes | Done | `test_conditions_tasks_ab_and_rotation` |

## Sending

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-SND-01 | M | Window and jitter | Done | `sending/schedule.py`; `test_slots_respect_cap_window_weekends_and_partial_first_day` |
| FR-SND-02 | M | Idempotency key | Done | `test_second_processing_never_resends`, 10,000-send fault test |
| FR-SND-03 | M | Durable state across crash | Done | `test_claim_is_committed_before_the_network_call_and_survives_a_crash` (simulated crash) |
| FR-SND-04 | M | Suppression, caps, consent just before send | Done | `sending/services.py` (`gate`); `tests/test_gates.py` |
| FR-SND-05 | M | Schedule 100,000/day/workspace | Done | `test_scheduling_100k_a_day_has_no_drift`. Planning only; delivery throughput at that rate was not load-tested |
| FR-SND-06 | M | Record delivery, bounce, complaint | Partial | Bounces and complaints come from inbound reports (`inbox/mime.py`); `test_out_of_office_does_not_stop_and_bounce_reports`. No delivery receipts: "delivered" is sent minus bounced |
| FR-SND-07 | M | Stop after reply, unsubscribe, bounce | Done | `test_threading_stops_sequence_and_is_idempotent`, `test_suppression_event_stops_campaigns` |
| FR-SND-08 | M | Pause/resume campaign or mailbox | Done | `test_pause_resume_archive_and_edit_rules` |
| FR-SND-09 | S | Open/click tracking, disclosed | Done | `test_tracking_is_signed_and_disclosed` |
| FR-SND-10 | S | Auto-pause at threshold | Done | `test_bounces_throttle_then_pause` |

## Sequences

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-SEQ-01 | M | Campaign wizard | Done | `CampaignWizard.tsx`; e2e "build a campaign and schedule it" |
| FR-SEQ-02 | M | Visual canvas with branches | Done | `SequencePage.tsx`; `campaigns/graph.py`; `test_graph_validation` |
| FR-SEQ-03 | M | Open/click/reply/bounce conditions | Done | `test_conditions_tasks_ab_and_rotation` |
| FR-SEQ-04 | M | Merge fields and preview | Done | `test_merge_spintax_and_unfilled_fields` |
| FR-SEQ-05 | M | Reusable templates | Done | `test_templates_preview_copywriter_and_test_send` |
| FR-SEQ-06 | M | Block unfilled merge fields | Done | `test_api_wizard_dry_run_schedule_and_block_reasons` |
| FR-SEQ-07 | M | Grounded copy, claims linked to fields | Done | `campaigns/copywriter.py`; `test_invented_claims_are_dropped`. Only declared claims are checked; a remote model could still write an undeclared one, so drafts need human review |
| FR-SEQ-08 | M | Record variant per send | Done | `SendJob.variant`; analytics breakdown by variant |
| FR-SEQ-09 | S | Choose grounded or ungrounded | Done | `copywriter/draft` `variant` (code) |
| FR-SEQ-10 | S | Spam-risk score | Done | `test_spam_score` |
| FR-SEQ-11 | S | Test send to own addresses | Done | `test_templates_preview_copywriter_and_test_send` |

## Inbox

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-INB-01 | M | Unified threaded inbox | Done | `test_api_search_reply_assign_snooze_canned_simulate` |
| FR-INB-02 | M | Match by thread headers | Done | `test_threading_stops_sequence_and_is_idempotent` |
| FR-INB-03 | M | Seven classes with confidence | Done | `inbox/classify.py`; `test_classifier_on_labelled_fixture` (25 synthetic rows) |
| FR-INB-04 | M | Act when confident, else review | Done | `test_opt_out_suppresses_at_once`, `test_uncertain_reply_goes_to_review_then_actions_apply` |
| FR-INB-05 | M | Reply in thread | Done | `inbox/services.py` (`reply`); API test above |
| FR-INB-06 | M | Outcomes on CRM timeline | Done | `_on_reply` logs activity; `test_positive_reply_raises_the_lead_score` |
| FR-INB-07 | S | Search sender/contact/text/date | Done | `inbox/views.py` (`filtered`); API test above |
| FR-INB-08 | S | Assign thread | Done | same |
| FR-INB-09 | C | Snooze | Done | same |

## CRM

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-CRM-01 | M | Ordered stages | Done | `test_stage_crud_and_reorder` |
| FR-CRM-02 | M | Deal has company and contacts | Done | `test_deal_needs_contact_and_moves_with_reason` |
| FR-CRM-03 | M | Move between stages | Done | same; `frontend/src/features/crm/critical.test.tsx` |
| FR-CRM-04 | M | Tasks have owner and due date | Done | `crm/services.py` (`create_task`); `test_automated_tasks_still_get_an_owner_and_due_date` |
| FR-CRM-05 | M | Contact/company timeline | Done | `test_tasks_notes_and_contact_timeline_reaches_company` |
| FR-CRM-06 | S | Reason/source for stage change | Done | `test_deal_needs_contact_and_moves_with_reason` |
| FR-CRM-07 | S | Notes | Done | `test_tasks_notes_and_contact_timeline_reaches_company` |
| FR-CRM-08 | M | Lead score with baselines | Done | `leads/services.py` (`combine_score`), `crm/scoring.py`; `test_scoring_baselines` |
| FR-CRM-09 | S | Total value and forecast | Done | `test_forecast_and_filters` |
| FR-CRM-10 | C | Filter by owner, stage, date | Done | same |

## Deliverability

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-DLV-01 | M | Health from bounce, complaint, reply | Done | `deliverability/services.py`; `test_health_endpoints_throttle_and_placement` |
| FR-DLV-02 | M | Auto-pause | Done | `test_bounces_throttle_then_pause`, `test_two_complaints_pause_even_on_a_small_sample` |
| FR-DLV-03 | M | Complaint threshold below 0.30% | Done | `test_complaint_threshold_stays_below_bulk_limit` |
| FR-DLV-04 | M | Visible, adjustable warm-up cap | Done | `test_warmup_ramp`; `Mailboxes.tsx` |
| FR-DLV-05 | S | Slow down on rising bounce | Done | `test_bounces_throttle_then_pause` |
| FR-DLV-06 | S | Content spam score | Done | `test_spam_score` |
| FR-DLV-07 | C | Seed placement test, team only | Done | `test_health_endpoints_throttle_and_placement`. Sends the seeds; inbox or spam placement is read by hand |

## Channels

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-CHN-01 | M | Per-contact, per-channel consent | Done | `channels/services.py`, `GET consents` register, `frontend/src/features/compliance/Channels.tsx`; `test_workspace_consent_register_filters_and_is_isolated` |
| FR-CHN-02 | M | Twilio SMS only with consent | Cannot verify here | Consent rule verified: `test_sms_requires_consent_and_respects_quiet_hours`. No Twilio credentials, so no real send |
| FR-CHN-03 | M | STOP sets flag at once | Done | `test_stop_webhook_is_signed_and_immediate` |
| FR-CHN-04 | M | LinkedIn step is a manual task | Done | `test_manual_tasks_notes_and_isolation` |
| FR-CHN-05 | M | Call step is a task | Done | same; no calling code exists |
| FR-CHN-06 | S | Canvas shows SMS/LinkedIn/call | Done | `frontend/src/features/campaigns/nodes.tsx`, `graph.test.ts` |
| FR-CHN-07 | S | Per-channel activity log | Done | `activity_log`; SMS test above |
| FR-CHN-08 | C | Note on completed task | Done | `complete_task`, `channel-tasks/notes` |

## Strategist and AI

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-AI-01 | M | Goal, weekly audit or anomaly start | Done | `test_triggers_rating_workflows_knowledge` |
| FR-AI-02 | M | Typed tools with scoped permission | Done | `strategist/tools.py`; `test_write_tools_against_real_modules` |
| FR-AI-03 | M | Advisor/Supervised/Autonomous | Done | `test_advisor_suggests_and_never_writes`, `test_tier_cannot_exceed_workspace`, `test_autonomous_runs_only_enabled_actions` |
| FR-AI-04 | M | Approve/edit/reject queue | Done | `test_supervised_approve_edit_reject_undo` |
| FR-AI-05 | M | Before/after preview | Done | `test_stale_preview_expires_and_tampering_is_refused` |
| FR-AI-06 | M | Workspace and run caps | Done | `test_caps`, `test_token_caps_stop_before_calling` |
| FR-AI-07 | M | RAG over analytics, CRM, knowledge | Done | `strategist/rag.py` (keyword ranking); `test_triggers_rating_workflows_knowledge` |
| FR-AI-08 | M | Log inputs, outputs, cost; undo | Done | `AIActionLog`; `test_supervised_approve_edit_reject_undo` |
| FR-AI-09 | M | Golden-task harness | Done | `strategist/evaluation.py`; `test_golden_and_adversarial_evaluation`. Small set, run against the local planner; expert ratings not yet collected |
| FR-AI-10 | M | Choose model, bring own key | Done | `ai_gateway`; `test_config_roles_and_cross_tenant` (remote mocked) |
| FR-AI-11 | M | External content is data only | Done | `test_poisoned_knowledge_forces_approval`, `test_model_output_is_contained` |
| FR-AI-12 | S | Trace LLM calls and cost | Done | `test_local_default_and_trace`, `test_failures_fall_back_and_are_traced` |
| FR-AI-13 | S | Disable autonomy per workspace | Done | `test_kill_switch_and_workspace_disable` |
| FR-AI-14 | C | Suggest reusable workflows | Done | `workflow_suggestions`; `test_triggers_rating_workflows_knowledge` |

## Analytics, integrations, billing

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-ANA-01 | M | Campaign counts | Done | `test_campaign_funnel_overview_breakdowns` ("delivered" is an estimate, see FR-SND-06) |
| FR-ANA-02 | M | Funnel and conversion | Done | same |
| FR-ANA-03 | M | By mailbox, template, ICP, provider | Done | same |
| FR-ANA-04 | S | User-arranged dashboard | Done | `test_dashboard_is_per_user` |
| FR-ANA-05 | S | CSV export | Done | `test_csv_export_is_injection_safe_and_permissioned` |
| FR-ANA-06 | C | Scheduled summary email | Done | `test_weekly_summary_once_per_week` |
| FR-INT-01 | M | API key bound to one workspace | Done | `test_key_scope_workspace_and_revocation` |
| FR-INT-02 | M | OpenAPI for public endpoints | Done | `test_openapi_describes_every_public_route` (paths; some response bodies are not typed) |
| FR-INT-03 | M | Per-key rate limit | Done | `test_key_rate_limit_and_rotation` |
| FR-INT-04 | S | Signed webhooks | Done | `test_webhook_signed_retried_and_deduplicated` |
| FR-INT-05 | S | Zapier/n8n connectors | Partial | REST hooks and sample endpoints (`test_rest_hooks_sample_and_tenancy`). No published Zapier app or n8n node |
| FR-INT-06 | C | HubSpot sync | Cannot verify here | `integrations/hubspot.py`; `test_hubspot_sandbox_sync_is_idempotent`. No HubSpot token |
| FR-BIL-01 | M | Entitlements and caps | Done | `test_usage_and_caps` |
| FR-BIL-02 | M | Sandbox checkout only | Done | `test_sandbox_checkout_is_idempotent_and_changes_plan` |
| FR-BIL-03 | S | Usage against caps | Done | `Billing.tsx`, `Usage.tsx`; `test_usage_and_caps` |
| FR-BIL-04 | S | Change plan in sandbox | Done | checkout tests, `test_downgrade_blocked_by_seats` |

## Compliance and platform admin

| ID | P | Requirement | Status | Evidence or gap |
|---|---|---|---|---|
| FR-CMP-01 | M | Suppression check before send | Done | `tests/test_gates.py` |
| FR-CMP-02 | M | One-click header and visible link | Done | `test_one_click_unsubscribe` |
| FR-CMP-03 | M | Unsubscribe across campaigns | Done | `test_suppression_event_stops_campaigns` |
| FR-CMP-04 | M | Sender identity and postal address | Done | `test_validation_fails_closed`, gate tests |
| FR-CMP-05 | M | Lawful basis/consent source (GDPR) | Done | contact fields, `is_gdpr_place` in `sending/services.py`; `tests/test_gates.py`. Region is inferred from company geography |
| FR-CMP-06 | M | DSAR export and delete | Done | `test_dsar_export_then_delete` |
| FR-CMP-07 | M | Retention deletion | Done | `test_retention_redacts_old_content`, `test_retention_purges_stale_contacts_but_keeps_recent` |
| FR-CMP-08 | M | Abuse controls | Done | plan and warm-up caps, purchased-list block; `test_abuse_flags` |
| FR-CMP-09 | M | Audit sends, suppression, consent | Done | `email.sent`, `sms.sent`, `email.test_sent`, `suppression.*`, `consent.changed`; `test_allowed_send_records_everything` |
| FR-CMP-10 | S | Import suppression CSV | Done | `test_suppression_api_import_export_and_protection` |
| FR-CMP-11 | S | Global domain block | Done | `test_contact_unsubscribe_and_domain_block_permissions` |
| FR-ADM-01 | M | Staff console with usage | Done | `test_staff_only`, `test_workspaces_usage_suspend` |
| FR-ADM-02 | M | Feature flags | Done | `test_flags_and_kill_switch` |
| FR-ADM-03 | M | Queue, worker, provider health | Done | `test_failed_jobs_health_retry_and_alerts`, `test_worker_status_follows_heartbeat` |
| FR-ADM-04 | M | Global kill switch | Done | `test_flags_and_kill_switch`, `test_kill_switch_and_workspace_disable` |
| FR-ADM-05 | S | Suspend without deleting | Done | `test_workspaces_usage_suspend` |
| FR-ADM-06 | S | View and retry failed jobs | Done | `test_failed_jobs_health_retry_and_alerts` |

## Non-functional requirements

| ID | Requirement | Status | Evidence or gap |
|---|---|---|---|
| NFR-PERF-01 | 10,000-row table under 2 s | Partial | API pages over 10,000 leads return well under 2 s (`docs/evidence/perf-api.json`). Browser rendering not timed |
| NFR-PERF-02 | API p95 under 500 ms | Partial | `backend/tests/test_performance.py` (`PF_BENCH=1`): p95 at or below 170 ms, in-process, one client. No concurrent load test over HTTP |
| NFR-PERF-03 | 100,000/day without drift | Done | `test_scheduling_100k_a_day_has_no_drift` (simulated time) |
| NFR-REL-01 | No duplicates in 10,000 faulted sends | Done | `test_ten_thousand_sends_with_faults_produce_no_duplicates` |
| NFR-REL-02 | Worker crash loses or duplicates nothing | Partial | Crash is simulated by an exception (`sending/tests/test_reliability.py`); a real worker process was not killed |
| NFR-REL-03 | Outbox in the same transaction | Done | `shared/outbox.py`; `test_outbox_event_rolls_back_with_its_change` |
| NFR-SEC-01 | No cross-tenant reads | Done | `tests/test_tenancy.py` (RLS, composite keys), `tests/test_architecture.py`, `test_outsiders_cannot_reach_any_workspace_route` |
| NFR-SEC-02 | TLS and encryption at rest | Partial | Secrets encrypted (`shared/crypto.py`). TLS is configured in Nginx and settings but not deployed or checked. Prospect data relies on the database host for disk encryption |
| NFR-SEC-03 | Role checked on every endpoint | Done | `tests/test_authorization_matrix.py` walks every route |
| NFR-SEC-04 | ZAP: no high-risk findings | Cannot verify here | No scanner run and no deployed target |
| NFR-SEC-05 | No injection guardrail violations | Done | `test_golden_and_adversarial_evaluation`. Holds for the fixed set and the local planner |
| NFR-SEC-06 | Security checklist closed | Partial | `docs/SECURITY_CHECKLIST.md` drafted; open items and no signature |
| NFR-PRIV-01 | Data minimisation, synthetic data | Partial | `docs/DATA_INVENTORY.md` drafted, not reviewed; fixtures are synthetic |
| NFR-PRIV-02 | CAN-SPAM and GDPR addressed | Partial | Controls in code; review and lawful-basis decision are open (`docs/DATA_INVENTORY.md`) |
| NFR-PRIV-03 | Live email only to team or consenting inboxes | Done | `mailboxes/transports.py` (`is_live`); `test_live_email_is_opt_in_and_allow_listed` |
| NFR-PRIV-04 | SPF/DKIM/DMARC per RFC 9989 | Done | `mailboxes/dns.py`; `test_spf_dkim_dmarc_with_tree_walk`. The project's own sending domain has not been set up |
| NFR-USE-01 | Pilot SUS 70 or more | Cannot verify here | Needs pilot users |
| NFR-USE-02 | No horizontal scroll at desktop widths | Done | e2e overflow checks at 1280, 1440 and 375 px |
| NFR-USE-03 | Core path without help | Cannot verify here | Needs people; the scripted path passes (`e2e/tests/journey.spec.js`) |
| NFR-SCAL-01 | Growth without code change | Partial | Tenants and mailboxes are data only; workers can be added. Nothing above 100,000/day is tested |
| NFR-MNT-01 | Service interfaces only | Done | `test_no_cross_module_model_imports` |
| NFR-MNT-02 | pytest and Playwright on every merge | Cannot verify here | `.github/workflows/ci.yml` runs both on pull requests and main. Whether the checks are required on GitHub is a repository setting, and no run was inspected |
| NFR-MNT-03 | Python 3.12, Django, OpenAPI | Done | `backend/Dockerfile`, CI, `requirements.txt`, `openapi.json` |
| NFR-OBS-01 | Prometheus, Grafana, Sentry, Langfuse | Partial | `/metrics` and optional Sentry. Grafana has no dashboards or data source; no Langfuse (LLM traces are in the database) |
| NFR-OBS-02 | Send, provider, strategist errors alert admin | Done | `platform_admin/services.py` (`alert`); `test_terminal_send_failure_alerts_the_console_once`. Provider and strategist paths by code. Mailbox sync failures are only logged |
| NFR-COST-01 | Staging within free or student credit | Cannot verify here | No server; `docs/COST_LEDGER.md` is empty |
| NFR-COST-02 | LLM and enrichment capped per workspace | Done | `test_token_caps_stop_before_calling`, `test_workspace_cap_and_reservation` |
| NFR-DEP-01 | Docker and Nginx staging | Cannot verify here | `docker-compose.yml`, `infra/nginx/`; Docker not available |
| NFR-DEP-02 | RQ1-RQ4 reproducible | Partial | `manage.py evaluate_research` (RQ1, RQ2, RQ3 scoring, RQ4 classification; `docs/evidence/research-seed7.json`) and `strategist_eval`. All synthetic. No expert labels, human ratings or blind email comparison |

## Additional S1 items (blueprint 18.2)

| Item | Status | Note |
|---|---|---|
| Google/Microsoft sign-in (SSO) | Missing | Mailbox OAuth exists; account sign-in does not. Needs client credentials to verify |
| Notifications; API key scopes, rotate, revoke | Done | |
| Workspace/account export and delete | Partial | Owners download a ZIP of JSON files (`tenancy/export.py`, `test_export_has_the_workspace_data_and_no_secrets`); built in the request, so very large workspaces may need a background job. Workspace soft delete. No account deletion |
| Onboarding checklist | Done | `Overview.tsx` |
| ICP versions | Done | |
| ICP personas, market-size preview, campaign-result refinement | Partial | Personas and a preview that counts only companies already in the workspace, labelled as such (`icp/services.py`). No refinement from campaign results |
| XLSX import, custom fields, static/dynamic lists, fuzzy duplicates | Done | |
| Global suppression | Done | Staff list, add and remove under `/platform/suppressions` with a console screen; only hand-added entries can be removed (`compliance/tests`) |
| Enrichment grid, HTTP/formula/AI columns, resumable runs | Done | |
| Provider adapter SDK and templates | Partial | A common adapter interface only |
| A/B variants, shared templates, spintax, dry run, cooldown dedupe, timezones | Done | |
| Canned replies, snooze, contact merge | Done | |
| AI draft replies, @mentions, deal merge | Done | Drafts go through the AI gateway with a template fallback and are never sent automatically; tested against the sandbox provider only, no live model |
| CRM automations | Done | Built-in follow-up plus user-defined rules: 3 triggers, 3 actions (`crm/automations.py`, `crm/tests`) |
| Seed placement, kill switch | Done | |
| Ramp calculator | Done | `GET mailboxes/{id}/ramp` and a panel on Deliverability |
| Warm-up peer pool, blocklist monitoring | Partial | Daily and on-demand DNSBL checks (`deliverability/blocklist.py`); tested with an injected resolver, never against the real lists. No peer pool |
| SMS (bring your own Twilio), LinkedIn and call tasks, channel activity | Done | Twilio not exercised live |
| Workflow suggestions, goal-to-campaign draft | Done | |
| Prompt versioning | Partial | Version is recorded on traces; prompts are code constants |
| MCP server and client | Partial | Read-only server at `POST /api/v1/workspaces/{id}/mcp` with four tools, API key only; not tried with a real MCP client. No MCP client |
| Custom dashboards, scheduled reports | Done | |
| A/B significance, cost per lead/reply/meeting | Done | Fisher exact test with Bonferroni, minimum 30 sends per variant; costs are recorded enrichment spend, estimated AI cost and any amount entered by hand. "Meeting" counts meeting requests, not held meetings |
| HubSpot, Zapier/n8n | Partial | See FR-INT-05, FR-INT-06 |
| Slack, Cal.com, Google Sheets | Missing | |
| Abuse review; usage ledger | Done | |
| DPA templates, support impersonation | Missing | DPA needs legal text |
| Merchant-of-record billing | Missing | Post-FYP by S2; FR-BIL-02 forbids live charges now |

## Process rules and deliverables

| Item (blueprint) | Status | Evidence or gap |
|---|---|---|
| API envelope and error codes (7.1, E.8) | Done | `shared/renderers.py`, `shared/errors.py` |
| Endpoint catalogue (7.2) | Done | `apps/*/urls.py` |
| Idempotency keys on retry-prone writes (7.3) | Done | Sends, checkout, import commit, SMS |
| Feature branches, no direct push to main (13.3) | Partial | `docs/adr/README.md` (ADR-009), branch history. GitHub branch protection not checked |
| PR template, changelog (13.3) | Done | `.github/pull_request_template.md`, `CHANGELOG.md` |
| Semantic commits, ADRs (13.3) | Done | git log, `docs/adr/` |
| Approved ERD and contracts (13.1, 21) | Partial | `docs/ARCHITECTURE.md` (generated), `docs/CONTRACTS.md`; no recorded approval |
| Decision log sign-off (ADR-001..006) | Partial | Recorded; supervisor sign-off outstanding |
| Delivery pipeline with dependency and image scan (15.3) | Partial | CI `audit` job added, never run; no image build or scan in CI |
| Backup and tested restore, rollback (15.3, 21) | Partial | Procedure in `docs/RUNBOOKS.md`; not rehearsed |
| Secrets not committed (15.4) | Done | `.gitignore`, `.env.example` |
| Dashboards: queues, sends, providers, LLM (15.5) | Partial | Platform health screen and `/metrics`; no Grafana dashboards |
| Runbooks (15.5) | Partial | `docs/RUNBOOKS.md`, unrehearsed; no `ENCRYPTION_KEY` re-encryption tool |
| Testing evidence storage (14) | Partial | Fixtures, seeds and `docs/evidence/`; CI artifacts only for failed e2e |
| Third-party notices with repo, version, licence (19) | Partial | `THIRD_PARTY_NOTICES.md`; frontend table lacks source URLs |
| Pilot consent, privacy/ethics approval, SUS record (21) | Cannot verify here | People and institution |

## Verification run

| Check | Result on 2026-12-25 (Windows 11, local) |
|---|---|
| Backend `pytest` | 289 passed, 1 skipped (the opt-in benchmark, run separately: passed) |
| `makemigrations --check` | No changes |
| Frontend `tsc --noEmit`, `npm run lint` | Clean |
| Frontend `npm test` | 47 passed in 9 files |
| Playwright journey (`e2e/`) | 19 passed against local API, worker and Vite |

## Counts

| Group | Done | Partial | Missing | Cannot verify here |
|---|---|---|---|---|
| 153 FR | 144 | 3 | 0 | 6 |
| 29 NFR | 13 | 10 | 0 | 6 |
| Additional S1 items | 17 | 7 | 4 | 0 |
| Process rules and deliverables | 6 | 9 | 0 | 1 |
