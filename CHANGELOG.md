# Changelog

API and database changes that others need to know about (blueprint 13.3).

## Unreleased
- UI: moved to Meta's Astryx design system (shell, buttons, badges, cards, avatars) with seven selectable themes.
- UI: dark theme, animated sign-in and sign-up, password checklist, page and data motion (off with reduced motion).
- Behaviour: the funnel's Deals step counts leads that are on a deal or won, not deal records; a step larger than
  the one before shows no conversion percentage.
- API: new `GET /api/v1/workspaces/{id}/consents` (workspace consent register).
- Behaviour: a workspace's `session_idle_minutes` now controls session expiry.
- Behaviour: never-verified addresses are verified before the first campaign email.
- Behaviour: tasks created without an assignee or due date get the workspace owner and tomorrow.
- Behaviour: identical unresolved job alerts are recorded once.
- Behaviour: live email now needs a non-empty `EMAIL_ALLOWLIST`; an empty list sends nothing for real.
- API: new workspace endpoints `POST inbox threads/{id}/draft-reply`, `POST deals/{id}/merge`,
  `PUT icps/{id}/personas`, `GET icps/{id}/market-preview`, `GET analytics/experiments`, `GET analytics/costs`,
  `GET mailboxes/{id}/ramp`, `POST domains/{id}/blocklist-check`, `GET|POST automations`,
  `PATCH|DELETE automations/{id}`, `GET export` (ZIP) and `POST mcp` (JSON-RPC, API key only).
- API: new staff endpoints `GET|POST /api/v1/platform/suppressions`, `DELETE /api/v1/platform/suppressions/{id}`.
- API: note create returns `mentioned`; ICPs include `personas`; deliverability domains include `blocklist`
  and `blocklist_checked_at`.
- Permissions: new owner-only `workspace.export`, which API keys can never hold.
- Behaviour: @mentions in notes notify the named member.
- Behaviour: the worker now looks sending domains up on DNS blocklists once a day; `DNSBL_MONITORING=0` turns it off.
- Database migrations: `crm.0002_automationrule`, `icp.0002_icp_personas`,
  `mailboxes.0003_sendingdomain_blocklist_and_more`.
- Fix: database connections are pooled and bounded (`DB_POOL_MAX`, default 10 per process); a burst of requests
  could exhaust PostgreSQL and return 500. Local runs serve the API with Waitress.
- Windows: `setup.bat` installs everything, `run.bat` starts the app and opens it.
