# Changelog

API and database changes that others need to know about (blueprint 13.3).

## Unreleased
- API: new `GET /api/v1/workspaces/{id}/consents` (workspace consent register).
- Behaviour: a workspace's `session_idle_minutes` now controls session expiry.
- Behaviour: never-verified addresses are verified before the first campaign email.
- Behaviour: tasks created without an assignee or due date get the workspace owner and tomorrow.
- Behaviour: identical unresolved job alerts are recorded once.
- Behaviour: live email now needs a non-empty `EMAIL_ALLOWLIST`; an empty list sends nothing for real.
- No database migrations.
