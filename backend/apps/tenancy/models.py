from django.db import models
from django.utils import timezone

from shared.models import UUIDModel
from shared.permissions import ROLES

ROLE_CHOICES = [(r, r) for r in ROLES]


class Account(UUIDModel):
    """Umbrella grouping that owns workspaces (ADR-001). Not a login."""
    name = models.CharField(max_length=120)
    created_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=12, default="active",
                              choices=[(s, s) for s in ("active", "suspended", "closed")])

    class Meta:
        db_table = "account"


class AccountMembership(UUIDModel):
    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    role = models.CharField(max_length=10, default="owner", choices=[("owner", "owner"), ("member", "member")])

    class Meta:
        db_table = "account_membership"
        constraints = [models.UniqueConstraint(fields=["account", "user"], name="uq_account_member")]


class Workspace(UUIDModel):
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="workspaces")
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=80)
    workspace_type = models.CharField(max_length=20, default="sales_team", choices=[
        (s, s) for s in ("sales_team", "agency_client", "individual")])
    company_website = models.URLField(blank=True)
    timezone = models.CharField(max_length=64, default="UTC")
    default_send_window = models.JSONField(default=dict)  # {"days":[0..4],"start":"09:00","end":"17:00"}
    postal_address = models.CharField(max_length=300, blank=True)  # FR-CMP-04
    sender_identity = models.CharField(max_length=160, blank=True)
    retention_days = models.PositiveIntegerField(default=730)
    session_idle_minutes = models.PositiveIntegerField(default=120)
    autonomy_tier = models.CharField(max_length=12, default="advisor",
                                     choices=[(s, s) for s in ("advisor", "supervised", "autonomous")])
    autonomous_enabled = models.BooleanField(default=False)
    status = models.CharField(max_length=10, default="active",
                              choices=[(s, s) for s in ("active", "suspended", "deleted")])
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "workspace"
        constraints = [models.UniqueConstraint(fields=["account", "slug"], name="uq_workspace_slug")]


class WorkspaceMembership(UUIDModel):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    status = models.CharField(max_length=10, default="active", choices=[("active", "active"), ("removed", "removed")])
    invited_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "workspace_membership"
        constraints = [
            models.UniqueConstraint(fields=["workspace", "user"], name="uq_ws_member"),
            models.CheckConstraint(condition=models.Q(role__in=ROLES), name="ck_ws_member_role"),
        ]
        indexes = [models.Index(fields=["user", "status"])]


class WorkspaceInvitation(UUIDModel):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=10, default="pending",
                              choices=[(s, s) for s in ("pending", "accepted", "revoked")])

    class Meta:
        db_table = "workspace_invitation"
        constraints = [models.UniqueConstraint(fields=["workspace", "email"],
                                               condition=models.Q(status="pending"), name="uq_pending_invite")]


class Notification(UUIDModel):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="+")
    user = models.ForeignKey("accounts.User", null=True, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=40)
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=500, blank=True)
    link = models.CharField(max_length=200, blank=True)
    read_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "notification"
        ordering = ["-created_at"]
