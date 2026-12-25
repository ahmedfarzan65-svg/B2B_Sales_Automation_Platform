# Personal data inventory (NFR-PRIV-01)

Draft prepared from the code on 2026-12-25. Not yet reviewed or approved by the project owner or supervisor.

| Data | Where | Why | Sent outside the platform | Removed by |
|---|---|---|---|---|
| User name, email, password hash, TOTP secret (encrypted) | `app_user` | Sign-in | Email address, to the configured SMTP server | Not yet: there is no account deletion |
| Prospect name, work email, job title, phone, LinkedIn URL | `contact` | Outreach and CRM | See below | DSAR delete, retention purge, contact delete |
| Lawful basis, consent source, channel consent | `contact`, `contact_channel_consent` | Compliance | No | With the contact |
| Sent mail, replies, SMS | `send_job`, `email_message`, `sms_message` | Delivery and inbox | Mail provider or Twilio | DSAR delete, retention |
| Enrichment responses and cache | `enrichment_result`, `enrichment_cache` | Waterfall and cost control | No | DSAR delete, cache expiry |
| Suppressed addresses | `suppression_entry` | Never contact again | No | Kept deliberately after erasure |
| Audit events (actor id, hashed IP) | `audit_event` | Accountability | No | Not purged |

## What leaves the platform

| Recipient | Data sent | When |
|---|---|---|
| Enrichment providers (Apollo, Hunter, PDL) | Name, company, company domain, email or LinkedIn URL of the one lead being looked up | Only with a workspace provider key; otherwise sandbox adapters send nothing |
| LLM provider chosen by the workspace | The record fields needed for the task (copywriting, reply classification, ICP drafting) | Only when a remote model is configured; the default local model sends nothing |
| Mail provider / SMTP | Recipient address and message | Only with `EMAIL_LIVE_SENDING=1` and an allow-listed recipient if a list is set |
| Twilio | Phone number and message | Only with credentials, consent and live sending |
| HubSpot | Contacts and deals | Only when a workspace connects it |
| Sentry | Errors, with `send_default_pii=False` | Only with `SENTRY_DSN` |

## Shared datasets and fixtures

Research fixtures and tests use generated records and reserved domains (`.example`, `.test`). The
classifier fixture (`backend/apps/inbox/fixtures/reply_labels.json`) is synthetic.

## Compliance review (NFR-PRIV-02): open items

| Obligation | Control in code | Still needed from a person |
|---|---|---|
| CAN-SPAM: identify sender, postal address, working opt-out | Send gate and footer, one-click unsubscribe | Review real message text |
| GDPR: lawful basis, access, erasure, retention | Basis/consent fields, send gate for EU/UK, DSAR, retention | Choose and document the lawful basis; privacy notice; legitimate interest assessment; DPA with each processor |
| SMS consent and STOP | Consent check, signed STOP webhook, quiet hours | Country-specific registration (e.g. A2P 10DLC) |
| Provider terms (ADR-005) | Per-workspace cache with TTL | Read each provider's terms before real use |
