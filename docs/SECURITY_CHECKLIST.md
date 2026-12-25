# Security checklist (NFR-SEC-06)

**Status: not closed, not signed.** It must be reviewed and signed before any pilot.

| # | Control | Evidence | State |
|---|---|---|---|
| 1 | Tenant isolation: membership check, forced RLS, composite keys | `tests/test_tenancy.py`, `tests/test_architecture.py`, `tests/test_authorization_matrix.py` | Verified by tests |
| 2 | Role checked on every workspace route; anonymous access only where intended | `tests/test_authorization_matrix.py` | Verified by tests |
| 3 | Password hashing, lockout, reset revokes sessions, CSRF, idle expiry, optional TOTP | `tests/test_auth.py` | Verified by tests |
| 4 | Secrets encrypted at rest and never returned | `shared/crypto.py`, `test_credentials_are_write_only` | Verified by tests |
| 5 | TLS, HSTS, secure cookies, CSP | `infra/nginx/default.conf.template`, `config/settings.py` | Configured; needs a deployed check |
| 6 | SSRF protection on user-supplied URLs | `shared/safehttp.py`, ICP and webhook tests | Verified by tests |
| 7 | CSV formula injection neutralised | `shared/csvsafe.py`, export tests | Verified by tests |
| 8 | Signed webhooks in and out | channel and integration tests | Verified by tests |
| 9 | Prompt-injection containment | strategist golden and adversarial cases | Verified on the fixed set only |
| 10 | Live email off by default | `test_live_email_is_opt_in_and_allow_listed` | Verified by tests |
| 11 | OWASP ZAP scan, no high-risk finding (NFR-SEC-04) | none | **Open** |
| 12 | Dependency and image scan | CI `audit` job (dependencies only) | **Open**: not yet run; no image scan |
| 13 | Backup taken and restore tested | `docs/RUNBOOKS.md` | **Open** |
| 14 | Production secrets in a secret store, rotation rehearsed | none | **Open** |

## Accepted risks

None recorded. Add each exception here with owner, reason and review date.

## Sign-off

| Name | Role | Date |
|---|---|---|
| | | |
