# Build log

Application logs are in `logs/` (not committed). This file records what was built and how it was checked.
Requirement-by-requirement status is in `TRACEABILITY.md`.

## Order of work
1. Read the blueprint; architecture, decision log and frontend blueprint (screens and verified licences).
2. Repository, portable PostgreSQL with restricted runtime role, shared foundation (RLS, permissions, outbox).
3. Backend modules with tests: data and intelligence, CRM, AI and platform, outreach and sending.
4. Frontend foundation, then screens for prospecting, CRM and analytics, and outreach.
5. Playwright journey, security scans, load check, requirement audit, run scripts.

## Defects found by checking and fixed
| Found by | Defect |
|---|---|
| Lead review | Merging contacts lost their tasks, notes and deal links |
| Screen agent | Worker health always "unknown": the heartbeat lived in one process's memory |
| Browser console | Filter dropdowns repeated values (default ordering broke `DISTINCT`) |
| Visual check | Stray scrollbar on tab bars; two identical export buttons |
| Screen agent | Campaign recipients fetched one request per row |
| Requirement audit | Missing audit events; workspace idle timeout ignored; unverified addresses could be emailed; an empty email allow-list allowed everyone |

## Checks run on this machine
| Check | Result |
|---|---|
| Backend tests, including 10,000-send fault injection | 289 passed, 1 opt-in benchmark skipped (passes when run alone) |
| Frontend types, lint, unit tests | clean; 47 passed |
| Browser journey, register to analytics, and 375 px overflow | passed |
| `npm audit`, `pip-audit` | no known vulnerabilities |
| `bandit` | two findings reviewed: cache-key hash (marked non-security), SQL built from fixed table names |
| Leads list, 10,000 rows, warm server | median about 110 ms, p95 under 300 ms |

## Not checked
External providers (no credentials), Docker/nginx deployment, ZAP scan, pilot usability, and load from
concurrent users over the network.
