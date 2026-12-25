# Operational runbooks (blueprint 15.5)

Written from the code; none has been rehearsed on a deployed server.

## Global kill switch
Platform console, Kill switch, give a reason and activate. It stops email, SMS and strategist actions in
all workspaces; queued work waits. Confirm on Health that send counts stop rising. Deactivate the same way.
Staff access: `python manage.py make_staff <email>`.

## Workspace suspend
Platform console, Workspaces, Suspend with a reason. Members keep read-only access and no data is deleted.
Reactivate from the same screen.

## Provider outage
Signs: `provider` or `sending` alerts in the console, rising errors on a run. Enrichment moves on to the
next provider by itself. To stop paid calls, cancel the run or remove the provider key. Mail refusals retry
with backoff; sends with an unknown outcome are never retried automatically, so check the provider's sent
folder before doing anything by hand. Resolve the alert when done.

## Mailbox revoke
Mailboxes, open the mailbox, Disconnect: stored tokens are destroyed. Also revoke the app at Google or
Microsoft. If a password leaked, change it at the provider first.

## Backup and restore (Docker staging)
Backup, daily, copied off the server and encrypted:

    docker compose exec -T db pg_dump -U postgres -Fc prospectflow > prospectflow-$(date +%F).dump

Restore test, monthly, into a scratch database:

    docker compose exec -T db createdb -U postgres -O pf_owner restore_check
    docker compose exec -T db pg_restore -U postgres -d restore_check < prospectflow-YYYY-MM-DD.dump
    docker compose exec db psql -U postgres -d restore_check -c "select count(*) from workspace"
    docker compose exec db dropdb -U postgres restore_check

Keep `ENCRYPTION_KEY` in a separate safe place: without it stored provider secrets cannot be read.

## Key rotation
- `DJANGO_SECRET_KEY`: replace and restart. Everyone is signed out; pending invitation, reset and
  unsubscribe links stop working, so avoid this while campaigns are recent unless the key leaked.
- Database passwords: `ALTER ROLE ... PASSWORD`, update `.env`, restart.
- `ENCRYPTION_KEY`: there is **no re-encryption command**. After replacing it, every mailbox, provider key,
  webhook secret and TOTP secret must be entered again.
- API keys and webhook secrets: rotate on the Integrations screens.

## Data breach response
1. Contain: kill switch, suspend affected workspaces, rotate the exposed secrets.
2. Preserve: database backup, `audit_event` rows and server logs.
3. Assess: which workspaces and people, which fields (see `DATA_INVENTORY.md`).
4. Notify: tell workspace owners; under GDPR a controller has 72 hours to tell the authority.
5. Record the incident, cause and fix in the decision log.

## Rollback (blueprint 15.3)
Check out the previous release tag and `docker compose up -d --build`. Migrations are not reversed
automatically: keep schema changes backward compatible for one release, or restore the backup.
