from django.urls import path

from . import views as v

urlpatterns = [
    path("workspaces", v.Workspaces.as_view()),
    path("workspaces/<uuid:workspace_id>", v.WorkspaceDetail.as_view()),
    path("invitations/<str:token>", v.InvitationLookup.as_view()),
    path("invitations/<str:token>/accept", v.InvitationAccept.as_view()),
]

workspace_urlpatterns = [
    path("switch-context", v.SwitchContext.as_view()),
    path("members", v.Members.as_view()),
    path("members/invitations", v.Invitations.as_view()),
    path("members/invitations/<uuid:invitation_id>", v.InvitationDetail.as_view()),
    path("members/<uuid:member_id>", v.MemberDetail.as_view()),
    path("audit", v.AuditLog.as_view()),
    path("audit/export", v.AuditExport.as_view()),
    path("usage", v.Usage.as_view()),
    path("export", v.Export.as_view()),
    path("notifications", v.Notifications.as_view()),
]
