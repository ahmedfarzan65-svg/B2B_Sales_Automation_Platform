"""HubSpot contacts/deals sync (FR-INT-06). Real CRM v3 adapter; a labelled sandbox when no token is stored.

Contacts are upserted by email. The HubSpot id of each synced deal is remembered on the deal timeline, so a
second sync updates instead of duplicating.
"""
import json
from urllib.parse import quote

from django.utils import timezone

from shared import safehttp
from shared.errors import ProviderUnavailable

API = "https://api.hubapi.com"
LIMIT = 100


class HubSpotAdapter:
    mode = "live"

    def __init__(self, token):
        self.token = token

    def _call(self, method, path, body):
        status, _, data, _ = safehttp.request(
            method, API + path, body=json.dumps(body).encode(), timeout=10,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        if status == 401:
            raise ProviderUnavailable("HubSpot rejected the access token.")
        if status >= 300 and status != 409:
            raise ProviderUnavailable(f"HubSpot returned HTTP {status}.")
        return status, json.loads(data or b"{}")

    def upsert_contact(self, contact):
        props = {"email": contact["email"], "firstname": contact.get("first_name", ""),
                 "lastname": contact.get("last_name", ""), "jobtitle": contact.get("job_title", ""),
                 "company": contact.get("company_name", "")}
        status, _ = self._call("POST", "/crm/v3/objects/contacts", {"properties": props})
        if status == 409:
            self._call("PATCH", f"/crm/v3/objects/contacts/{quote(contact['email'])}?idProperty=email",
                       {"properties": props})

    def upsert_deal(self, deal, external_id=None):
        props = {"dealname": deal["name"], "amount": deal["value"], "description": deal["stage"]}
        if deal.get("close_date"):
            props["closedate"] = deal["close_date"]
        if external_id:
            self._call("PATCH", f"/crm/v3/objects/deals/{quote(external_id)}", {"properties": props})
            return external_id
        _, data = self._call("POST", "/crm/v3/objects/deals", {"properties": props})
        return str(data.get("id", ""))


class SandboxAdapter:
    mode = "sandbox"

    def upsert_contact(self, contact):
        return None

    def upsert_deal(self, deal, external_id=None):
        return external_id or f"sandbox-{deal['id'][:8]}"


def adapter_for(ws):
    from apps.enrichment import services as enrichment
    credential = enrichment.get_credential(ws, "hubspot")
    return HubSpotAdapter(credential[0]) if credential else SandboxAdapter()


def status(ws):
    from apps.audit.services import query
    last = query(ws, "hubspot.synced").order_by("-created_at").first()
    return {"mode": adapter_for(ws).mode,
            "last_sync": {"at": last.created_at, **last.metadata} if last else None}


def sync(ws, actor):
    from apps.audit.services import record
    from apps.contacts import services as contacts
    from apps.crm import services as crm

    adapter = adapter_for(ws)
    deals = list(crm.filter_deals(ws).select_related("stage").prefetch_related("deal_contacts__contact")
                 .order_by("-updated_at")[:LIMIT])
    people = {dc.contact_id: dc.contact for d in deals for dc in d.deal_contacts.all() if dc.contact.email}
    result = {"mode": adapter.mode, "contacts": 0, "deals": 0, "errors": [],
              "started_at": timezone.now().isoformat()}
    for contact in people.values():
        try:
            adapter.upsert_contact(contacts.merge_fields(contact))
            result["contacts"] += 1
        except ProviderUnavailable as exc:
            result["errors"].append(str(exc.detail))
            break
    for deal in deals:
        if result["errors"]:
            break
        known = crm.timeline(ws, "deal", deal.id).filter(activity_type="hubspot_sync",
                                                         payload__mode=adapter.mode).first()
        external_id = known.payload["hubspot_id"] if known else None
        try:
            new_id = adapter.upsert_deal({
                "id": str(deal.id), "name": deal.name, "value": str(deal.value), "stage": deal.stage.name,
                "close_date": deal.close_date.isoformat() if deal.close_date else None}, external_id)
        except ProviderUnavailable as exc:
            result["errors"].append(str(exc.detail))
            break
        if not known and new_id:
            crm.log_activity(ws.id, "deal", deal.id, "hubspot_sync", f"Synced to HubSpot ({adapter.mode})",
                             {"hubspot_id": new_id, "mode": adapter.mode}, actor)
        result["deals"] += 1
    if result["errors"]:
        from apps.platform_admin.services import alert
        alert(ws.id, "hubspot", result["errors"][0])
    record(ws, actor, "hubspot.synced", metadata=result)
    return result
