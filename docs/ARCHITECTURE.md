# Architecture and data model

## Runtime

```mermaid
flowchart LR
    B[Browser: React app] -->|HTTPS, cookie + CSRF| N[Nginx: TLS and static files]
    K[API clients, Zapier, n8n] -->|API key| N
    N --> A[Django API]
    A --> P[(PostgreSQL, forced RLS)]
    A --> O[[Outbox table]]
    O --> W[Worker: Celery in staging, run_worker locally]
    B2[Beat / scheduler tick] --> W
    W --> P
    W --> R[(Redis: broker, staging only)]
    W -->|adapters| X[SMTP, IMAP, enrichment providers, Twilio, LLM, HubSpot]
```

## Send path

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant Q as send_job
    participant G as Gate
    participant M as Mail transport
    S->>Q: create job (unique idempotency key)
    S->>Q: claim due job (row lock), commit "sending"
    Q->>G: suppression, consent, caps, kill switch, footer
    G-->>Q: allow, postpone or block
    Q->>M: send
    M-->>Q: sent, refused (retry) or unknown (never retried)
```

## Entity relationships

Generated from the Django models. Every table listed below also carries `workspace_id` (omitted from the
diagram to keep it readable): `abuse_flag`, `activity`, `ai_action_log`, `ai_trace`, `api_key`, `approval_request`, `audit_event`, `campaign`, `campaign_enrollment`, `canned_reply`, `checkout_session`, `company`, `company_fit_score`, `contact`, `contact_channel_consent`, `custom_field_definition`, `dashboard_layout`, `data_subject_request`, `deal`, `deal_contact`, `deliverability_policy`, `delivery_event`, `email_message`, `email_thread`, `enrichment_cache`, `enrichment_column`, `enrichment_estimate`, `enrichment_result`, `enrichment_run`, `feature_flag`, `field_provenance`, `health_snapshot`, `icp`, `icp_job`, `icp_seed_account`, `icp_source`, `icp_version`, `import_preview`, `job_alert`, `knowledge_chunk`, `knowledge_document`, `lead`, `lead_list`, `lead_list_item`, `llm_model_config`, `mailbox`, `mailbox_token`, `message_template`, `note`, `notification`, `pipeline`, `pipeline_stage`, `provider_credential`, `provider_stat`, `reply_classification`, `send_attempt`, `send_job`, `sending_domain`, `sequence`, `sms_message`, `strategist_run`, `suppression_decision`, `suppression_entry`, `task`, `usage_ledger_entry`, `webhook_delivery`, `webhook_endpoint`, `workspace_entitlement`, `workspace_invitation`, `workspace_membership`.

```mermaid
erDiagram
    app_user ||--o{ account : "created_by"
    account ||--o{ account_membership : "account"
    app_user ||--o{ account_membership : "user"
    app_user ||--o{ activity : "actor"
    strategist_run ||--o{ ai_action_log : "run"
    app_user ||--o{ api_key : "created_by"
    strategist_run ||--o{ approval_request : "run"
    app_user ||--o{ approval_request : "reviewed_by"
    app_user ||--o{ audit_event : "actor"
    icp_version ||--o{ campaign : "icp_version"
    lead_list ||--o{ campaign : "audience_list"
    app_user ||--o{ campaign : "created_by"
    campaign ||--o{ campaign_enrollment : "campaign"
    sequence ||--o{ campaign_enrollment : "sequence"
    lead ||--o{ campaign_enrollment : "lead"
    plan ||--o{ checkout_session : "plan"
    app_user ||--o{ checkout_session : "created_by"
    company ||--o{ company_fit_score : "company"
    icp_version ||--o{ company_fit_score : "icp_version"
    company ||--o{ contact : "company"
    contact ||--o{ contact_channel_consent : "contact"
    app_user ||--o{ dashboard_layout : "user"
    app_user ||--o{ data_subject_request : "requested_by"
    company ||--o{ deal : "company"
    pipeline_stage ||--o{ deal : "stage"
    app_user ||--o{ deal : "owner"
    deal ||--o{ deal_contact : "deal"
    contact ||--o{ deal_contact : "contact"
    send_job ||--o{ delivery_event : "send_job"
    email_thread ||--o{ email_message : "thread"
    mailbox ||--o{ email_thread : "mailbox"
    contact ||--o{ email_thread : "contact"
    campaign ||--o{ email_thread : "campaign"
    app_user ||--o{ email_thread : "assignee"
    enrichment_run ||--o{ enrichment_result : "run"
    lead ||--o{ enrichment_result : "lead"
    app_user ||--o{ enrichment_run : "created_by"
    mailbox ||--o{ health_snapshot : "mailbox"
    app_user ||--o{ icp : "created_by"
    icp ||--o{ icp_job : "icp"
    icp ||--o{ icp_seed_account : "icp"
    company ||--o{ icp_seed_account : "company"
    icp ||--o{ icp_source : "icp"
    icp ||--o{ icp_version : "icp"
    app_user ||--o{ icp_version : "created_by"
    app_user ||--o{ import_preview : "created_by"
    knowledge_document ||--o{ knowledge_chunk : "document"
    company ||--o{ lead : "company"
    contact ||--o{ lead : "contact"
    icp_version ||--o{ lead : "icp_version"
    app_user ||--o{ lead : "owner"
    app_user ||--o{ lead_list : "created_by"
    lead_list ||--o{ lead_list_item : "lead_list"
    lead ||--o{ lead_list_item : "lead"
    mailbox ||--o{ mailbox_token : "mailbox"
    app_user ||--o{ note : "author"
    app_user ||--o{ notification : "user"
    app_user ||--o{ one_time_token : "user"
    pipeline ||--o{ pipeline_stage : "pipeline"
    app_user ||--o{ platform_staff_membership : "user"
    app_user ||--o{ provider_credential : "created_by"
    email_message ||--o{ reply_classification : "message"
    app_user ||--o{ reply_classification : "reviewed_by"
    send_job ||--o{ send_attempt : "send_job"
    campaign ||--o{ send_job : "campaign"
    campaign_enrollment ||--o{ send_job : "enrollment"
    mailbox ||--o{ send_job : "mailbox"
    contact ||--o{ send_job : "contact"
    message_template ||--o{ send_job : "template"
    campaign ||--o{ sequence : "campaign"
    contact ||--o{ sms_message : "contact"
    app_user ||--o{ strategist_run : "actor"
    send_job ||--o{ suppression_decision : "send_job"
    app_user ||--o{ task : "assignee"
    contact ||--o{ task : "contact"
    deal ||--o{ task : "deal"
    webhook_endpoint ||--o{ webhook_delivery : "endpoint"
    account ||--o{ workspace : "account"
    plan ||--o{ workspace_entitlement : "plan"
    app_user ||--o{ workspace_invitation : "invited_by"
    app_user ||--o{ workspace_membership : "user"
    app_user ||--o{ workspace_membership : "invited_by"
```
