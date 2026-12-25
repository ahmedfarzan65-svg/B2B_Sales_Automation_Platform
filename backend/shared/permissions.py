"""Permission registry and role matrix (ADR-002). Version controlled; the DB never widens it."""

OWNER, ADMIN, MEMBER, VIEWER = "owner", "admin", "member", "viewer"
ROLES = (OWNER, ADMIN, MEMBER, VIEWER)

_READ = {
    "workspace.read", "members.read", "usage.read", "icp.read", "leads.read", "lists.read", "enrichment.read",
    "mailboxes.read", "campaigns.read", "inbox.read", "crm.read", "deliverability.read", "analytics.read",
    "channels.read", "strategist.read", "compliance.read",
}
_WORK = {
    "icp.write", "leads.write", "leads.import", "lists.write", "enrichment.run", "campaigns.write",
    "campaigns.send", "inbox.write", "inbox.review", "crm.write", "channels.write", "strategist.run",
    "analytics.export",
}
_ADMIN = {
    "workspace.configure", "members.manage", "audit.read", "mailboxes.manage", "providers.manage",
    "deliverability.manage", "strategist.approve", "strategist.configure", "compliance.manage",
    "integrations.manage", "billing.read", "leads.delete",
}
_OWNER = {"billing.manage", "workspace.delete", "workspace.export", "audit.export", "members.manage_owners"}

MATRIX = {
    VIEWER: frozenset(_READ),
    MEMBER: frozenset(_READ | _WORK),
    ADMIN: frozenset(_READ | _WORK | _ADMIN),
    OWNER: frozenset(_READ | _WORK | _ADMIN | _OWNER),
}
ALL = MATRIX[OWNER]


def has(role, code):
    assert code in ALL, f"unknown permission {code}"
    return code in MATRIX.get(role, ())
