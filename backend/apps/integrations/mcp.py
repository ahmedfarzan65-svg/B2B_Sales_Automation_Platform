"""A minimal read-only Model Context Protocol server over HTTP (blueprint 18.2).

One JSON-RPC message per POST, no sessions and no server-initiated messages. Every tool is read-only and is
listed and callable only when the API key holds its scope.
"""
from shared.errors import APIError

PROTOCOL_VERSION = "2025-06-18"
MAX_ROWS = 50
_LIMIT = {"type": "integer", "minimum": 1, "maximum": MAX_ROWS, "default": 20}


def _limit(args):
    value = args.get("limit", 20)
    return max(1, min(value, MAX_ROWS)) if isinstance(value, int) else 20


def _search_leads(ws, args):
    from apps.leads.services import search
    query = search(ws, {"q": str(args.get("query") or ""), "status": args.get("status")})
    return [{"id": str(lead.id), "status": lead.status, "score": float(lead.score),
             "company": lead.company.name if lead.company else None,
             "name": f"{lead.contact.first_name} {lead.contact.last_name}".strip() if lead.contact else None,
             "job_title": lead.contact.job_title if lead.contact else None,
             "email": lead.contact.email if lead.contact else None}
            for lead in query.select_related("company", "contact")[:_limit(args)]]


def _list_campaigns(ws, args):
    from apps.campaigns.services import queryset
    return [{"id": str(c.id), "name": c.name, "status": c.status} for c in queryset(ws)[:_limit(args)]]


def _pipeline_summary(ws, args):
    from apps.crm.services import pipeline_summary
    return pipeline_summary(ws)


def _funnel(ws, args):
    from apps.analytics.services import funnel
    return funnel(ws)


def _schema(**properties):
    return {"type": "object", "properties": properties, "additionalProperties": False}


TOOLS = {  # name: (scope, description, input schema, function)
    "search_leads": ("leads.read", "Search this workspace's leads, best score first.",
                     _schema(query={"type": "string"}, status={"type": "string"}, limit=_LIMIT), _search_leads),
    "list_campaigns": ("campaigns.read", "List outreach campaigns and their status.",
                       _schema(limit=_LIMIT), _list_campaigns),
    "pipeline_summary": ("crm.read", "Deals per stage of the default pipeline with weighted value.",
                         _schema(), _pipeline_summary),
    "funnel": ("analytics.read", "Leads, contacted, replied, deals and won, with conversion.",
               _schema(), _funnel),
}


class RPCError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def handle(ws, allowed, method, params):
    """`allowed(scope) -> bool`. Returns the JSON-RPC result."""
    if method == "initialize":
        return {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                "serverInfo": {"name": "prospectflow", "version": "1"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": name, "description": text, "inputSchema": schema,
                           "annotations": {"readOnlyHint": True}}
                          for name, (scope, text, schema, _) in TOOLS.items() if allowed(scope)]}
    if method == "tools/call":
        tool = TOOLS.get(params.get("name"))
        args = params.get("arguments") or {}
        if tool is None or not allowed(tool[0]) or not isinstance(args, dict):
            raise RPCError(-32602, "Unknown tool or missing scope.")
        try:
            return {"content": [{"type": "text", "text": _dump(tool[3](ws, args))}], "isError": False}
        except APIError as exc:
            return {"content": [{"type": "text", "text": str(exc.detail)}], "isError": True}
    raise RPCError(-32601, "Method not found.")


def _dump(value):
    import json

    from django.core.serializers.json import DjangoJSONEncoder
    return json.dumps(value, cls=DjangoJSONEncoder, ensure_ascii=False)
