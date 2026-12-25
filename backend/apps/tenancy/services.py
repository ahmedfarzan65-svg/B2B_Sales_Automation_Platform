"""WorkspaceService, MembershipService, PermissionService."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Min
from django.utils import timezone
from django.utils.text import slugify

from shared import permissions as perms
from shared.api import Membership
from shared.crypto import hash_token, new_token
from shared.mail import send_system
from shared.db import set_workspace
from shared.errors import Conflict, Forbidden, Invalid, NotFound, RuleFailed

from .models import Account, AccountMembership, Notification, Workspace, WorkspaceInvitation, WorkspaceMembership

INVITE_TTL = timedelta(days=5)
MAX_OWNED_WORKSPACES = 25


def active_workspaces():
    return Workspace.objects.filter(status="active")


def get_workspace(workspace_id):
    return Workspace.objects.filter(id=workspace_id).exclude(status="deleted").first()


def resolve_membership(request, workspace_id):
    """Object-level gate for every workspace route. Unknown and foreign workspaces look identical."""
    api_key = getattr(request, "api_key", None)
    if api_key is not None and str(api_key.workspace_id) != str(workspace_id):
        raise NotFound()
    row = (WorkspaceMembership.objects.select_related("workspace")
           .filter(workspace_id=workspace_id, user=request.user, status="active")
           .exclude(workspace__status="deleted").first())
    if row is None:
        raise NotFound()
    if row.workspace.status == "suspended" and request.method not in ("GET", "HEAD", "OPTIONS"):
        raise Forbidden("This workspace is suspended. It is read-only until support reactivates it.")
    return Membership(row.workspace, row.role)


def role_of(workspace_id, user_id):
    row = WorkspaceMembership.objects.filter(workspace_id=workspace_id, user_id=user_id, status="active").first()
    return row.role if row else None


def idle_timeout_seconds(user):
    """FR-WS-12: the strictest inactivity limit among the user's workspaces, or None without one."""
    minutes = workspaces_for(user).aggregate(m=Min("workspace__session_idle_minutes"))["m"]
    return minutes * 60 if minutes else None


def require_member(workspace, user_id):
    """For assigning owners/assignees: the target must belong to this workspace."""
    if role_of(workspace.id, user_id) is None:
        raise Invalid("That user is not a member of this workspace.")


def member_ids(workspace_id, permission=None):
    rows = WorkspaceMembership.objects.filter(workspace_id=workspace_id, status="active")
    return [r.user_id for r in rows if permission is None or perms.has(r.role, permission)]


def member_directory(workspace_id):
    """Active members as plain data, for modules that need to address people."""
    rows = (WorkspaceMembership.objects.select_related("user")
            .filter(workspace_id=workspace_id, status="active").order_by("user__email"))
    return [{"user_id": r.user_id, "email": r.user.email, "name": r.user.full_name or r.user.email, "role": r.role}
            for r in rows]


def workspaces_for(user):
    return (WorkspaceMembership.objects.select_related("workspace")
            .filter(user=user, status="active").exclude(workspace__status="deleted")
            .order_by("workspace__name"))


def notify(workspace_id, kind, title, body="", link="", user_id=None):
    return Notification.objects.create(workspace_id=workspace_id, user_id=user_id, kind=kind,
                                       title=title[:160], body=body[:500], link=link[:200])


def _unique_slug(account, name):
    base = slugify(name)[:60] or "workspace"
    slug, n = base, 1
    while Workspace.objects.filter(account=account, slug=slug).exists():
        n += 1
        slug = f"{base}-{n}"
    return slug


@transaction.atomic
def create_workspace(user, *, name, workspace_type="sales_team", company_website="", timezone_name="UTC"):
    """Workspace + Owner membership + plan commit together (blueprint E.1)."""
    from apps.audit.services import record
    from apps.billing.services import assign_default_plan
    if not user.email_verified_at:
        raise Forbidden("Verify your email before creating a workspace.")
    owned = AccountMembership.objects.filter(user=user, role="owner").select_related("account").first()
    account = owned.account if owned else Account.objects.create(name=name, created_by=user)
    if not owned:
        AccountMembership.objects.create(account=account, user=user, role="owner")
    if account.workspaces.exclude(status="deleted").count() >= MAX_OWNED_WORKSPACES:
        raise RuleFailed("Workspace limit reached for this account.")
    workspace = Workspace.objects.create(
        account=account, name=name, slug=_unique_slug(account, name), workspace_type=workspace_type,
        company_website=company_website, timezone=timezone_name,
        default_send_window={"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "17:00"})
    WorkspaceMembership.objects.create(workspace=workspace, user=user, role=perms.OWNER)
    set_workspace(workspace.id)
    assign_default_plan(workspace)
    record(workspace, user, "workspace.created", workspace)
    return workspace


def _check_assignable(actor_role, role):
    if role not in perms.ROLES:
        raise Invalid("Unknown role.")
    if role == perms.OWNER and not perms.has(actor_role, "members.manage_owners"):
        raise Forbidden("Only an owner can grant the owner role.")


@transaction.atomic
def invite(workspace, actor, actor_role, email, role):
    from apps.audit.services import record
    from apps.billing.services import limit
    _check_assignable(actor_role, role)
    email = email.strip().lower()
    if WorkspaceMembership.objects.filter(workspace=workspace, user__email=email, status="active").exists():
        raise Conflict("That person is already a member.")
    seats = limit(workspace, "members")
    taken = (WorkspaceMembership.objects.filter(workspace=workspace, status="active").count()
             + WorkspaceInvitation.objects.filter(workspace=workspace, status="pending").exclude(email=email).count())
    if seats and taken >= seats:
        raise RuleFailed("Your plan has no free seats.", code="cap_reached")
    token = new_token()
    invitation, _ = WorkspaceInvitation.objects.update_or_create(
        workspace=workspace, email=email, status="pending",
        defaults={"role": role, "token_hash": hash_token(token), "invited_by": actor,
                  "expires_at": timezone.now() + INVITE_TTL})
    record(workspace, actor, "member.invited", invitation, {"email": email, "role": role})
    link = f"{settings.PUBLIC_BASE_URL}/invite/{token}"
    send_system(f"You're invited to {workspace.name} on ProspectFlow",
                f"{actor.full_name} invited you to join {workspace.name} as {role}.\n\nAccept: {link}\n\n"
                "The link expires in 5 days.", email)
    return invitation, token


def find_invitation(token):
    inv = (WorkspaceInvitation.objects.select_related("workspace", "invited_by")
           .filter(token_hash=hash_token(token), status="pending", expires_at__gt=timezone.now()).first())
    if inv is None or inv.workspace.status == "deleted":
        raise NotFound("This invitation is invalid or has expired.")
    return inv


@transaction.atomic
def accept_invitation(token, user):
    from apps.audit.services import record
    inv = find_invitation(token)
    if inv.email != user.email:
        raise Forbidden("Sign in with the email address that was invited.")
    if not user.email_verified_at:
        # Holding the emailed token proves control of the invited address.
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
    WorkspaceMembership.objects.update_or_create(
        workspace=inv.workspace, user=user,
        defaults={"role": inv.role, "status": "active", "invited_by": inv.invited_by})
    inv.status, inv.accepted_at = "accepted", timezone.now()
    inv.save(update_fields=["status", "accepted_at"])
    set_workspace(inv.workspace_id)
    record(inv.workspace, user, "member.joined", inv, {"role": inv.role})
    return inv.workspace


def _owner_guard(member):
    owners = WorkspaceMembership.objects.select_for_update().filter(
        workspace=member.workspace, role=perms.OWNER, status="active")
    if member.role == perms.OWNER and len(list(owners)) <= 1:
        raise RuleFailed("A workspace must keep at least one owner.")


@transaction.atomic
def change_role(workspace, actor, actor_role, member_id, role):
    from apps.audit.services import record
    member = WorkspaceMembership.objects.filter(workspace=workspace, id=member_id, status="active").first()
    if member is None:
        raise NotFound()
    _check_assignable(actor_role, role)
    if member.role == perms.OWNER and not perms.has(actor_role, "members.manage_owners"):
        raise Forbidden("Only an owner can change another owner.")
    if role != perms.OWNER:
        _owner_guard(member)
    old, member.role = member.role, role
    member.save(update_fields=["role"])
    record(workspace, actor, "member.role_changed", member, {"from": old, "to": role})
    return member


@transaction.atomic
def remove_member(workspace, actor, actor_role, member_id):
    from apps.audit.services import record
    member = WorkspaceMembership.objects.filter(workspace=workspace, id=member_id, status="active").first()
    if member is None:
        raise NotFound()
    if member.role == perms.OWNER and not perms.has(actor_role, "members.manage_owners"):
        raise Forbidden("Only an owner can remove another owner.")
    _owner_guard(member)
    member.status = "removed"
    member.save(update_fields=["status"])
    record(workspace, actor, "member.removed", member)
