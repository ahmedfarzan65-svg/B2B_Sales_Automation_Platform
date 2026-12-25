from django.urls import path

from . import views

urlpatterns = [path("oauth/callback", views.OAuthCallback.as_view())]
workspace_urlpatterns = [
    path("mailboxes", views.Mailboxes.as_view()),
    path("mailboxes/sandbox", views.SandboxMailbox.as_view()),
    path("mailboxes/smtp", views.SMTPMailbox.as_view()),
    path("mailboxes/oauth/<str:provider>/start", views.OAuthStart.as_view()),
    path("mailboxes/<uuid:mailbox_id>", views.MailboxDetail.as_view()),
    path("mailboxes/<uuid:mailbox_id>/ramp", views.MailboxRamp.as_view()),
    *[path(f"mailboxes/<uuid:mailbox_id>/{a}", views.MailboxAction.as_view(), {"action": a})
      for a in ("pause", "resume", "sync")],
    path("domains", views.Domains.as_view()),
    path("domains/<uuid:domain_id>", views.DomainDetail.as_view()),
    path("domains/<uuid:domain_id>/check", views.DomainCheck.as_view()),
]
