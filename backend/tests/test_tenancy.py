import pytest
from django.db import IntegrityError, transaction

from shared.db import workspace_context

pytestmark = pytest.mark.django_db


def test_outsider_sees_nothing(owner, outsider):
    for path in ("members", "audit", "usage"):
        r = outsider.client.get(owner.url(path))
        assert r.status_code == 404, path


def test_role_matrix(owner, member, viewer):
    assert viewer.get("members").status_code == 200
    assert viewer.get("audit").status_code == 403
    assert member.post("members/invitations", {"email": "z@example.test", "role": "member"}).status_code == 403
    assert owner.post("members/invitations", {"email": "z@example.test", "role": "member"}).status_code == 202


def test_admin_cannot_mint_owner(make_actor, owner):
    admin = make_actor("ada", workspace=owner.workspace, role="admin")
    assert admin.post("members/invitations", {"email": "z@example.test", "role": "owner"}).status_code == 403


def test_last_owner_is_protected(owner):
    from apps.tenancy.models import WorkspaceMembership
    m = WorkspaceMembership.objects.get(workspace=owner.workspace, user=owner.user)
    assert owner.patch(f"members/{m.id}", {"role": "viewer"}).status_code == 422
    assert owner.delete(f"members/{m.id}").status_code == 422


def test_invitation_accept_gives_role_in_second_workspace(owner, outsider):
    r = owner.post("members/invitations", {"email": outsider.user.email, "role": "viewer"})
    from django.core import mail
    token = mail.outbox[-1].body.split("/invite/")[1].split()[0]
    assert r.status_code == 202
    assert outsider.client.post(f"/api/v1/invitations/{token}/accept").status_code == 200
    roles = {w["role"] for w in outsider.client.get("/api/v1/auth/me").json()["data"]["workspaces"]}
    assert roles == {"owner", "viewer"}


def test_rls_hides_rows_even_for_unfiltered_queries(owner, outsider):
    from apps.companies.models import Company
    with owner.ctx():
        Company.objects.create(workspace=owner.workspace, name="Secret Co")
    with outsider.ctx():
        assert Company.objects.count() == 0
        assert Company.objects.filter(workspace=owner.workspace).count() == 0
    with workspace_context(None):
        assert Company.objects.count() == 0


def test_rls_blocks_cross_tenant_writes(owner, outsider):
    from apps.companies.models import Company
    with pytest.raises(Exception, match="row-level security"):
        with outsider.ctx(), transaction.atomic():
            Company.objects.create(workspace=owner.workspace, name="Planted")


def test_composite_fk_blocks_cross_workspace_links(owner, outsider):
    from apps.companies.models import Company
    from apps.contacts.models import Contact
    with owner.ctx():
        company = Company.objects.create(workspace=owner.workspace, name="A")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            with outsider.ctx():
                Contact.objects.create(workspace=outsider.workspace, company_id=company.id)
                from django.db import connection
                with connection.cursor() as cur:
                    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_audit_written(owner):
    owner.post("members/invitations", {"email": "z@example.test", "role": "member"})
    actions = [e["action"] for e in owner.get("audit").json()["data"]]
    assert "member.invited" in actions and "workspace.created" in actions
