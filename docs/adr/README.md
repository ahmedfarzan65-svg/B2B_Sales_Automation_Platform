# Decision log

The blueprint marks these [OPEN]/[REC]; the project owner delegated them ("go with what is recommended").
They still need supervisor sign-off before being treated as binding.

| ADR | Question | Decision |
|---|---|---|
| 001 | What is an Account? | A billing umbrella that owns workspaces. Created with the first workspace; membership is separate from workspace membership. |
| 002 | Role permissions | Role defaults plus explicit permission codes in `backend/shared/permissions.py`. |
| 003 | RLS context | Transaction-local `app.workspace_id`, FORCE RLS, restricted runtime role, plus application checks. |
| 004 | Browser auth | HttpOnly cookie session + CSRF. API keys (workspace-scoped) for integrations. |
| 005 | Provider data cache | Per-workspace cache with TTL; review each provider's terms before real use. |
| 006 | Email in dev/test | Sandbox transport by default; live only with EMAIL_LIVE_SENDING and an allow-list. |
| 007 | Cross-workspace jobs | Workers iterate workspaces and set context; no BYPASSRLS role exists. |
| 008 | Local runtime without Docker | Portable PostgreSQL and a DB-polling worker; Docker Compose with Redis + Celery for staging. |
| 009 | Source control | Blueprint forbids direct pushes to main: module work is committed on feature branches and merged into main after tests pass. |
