from django.urls import path

from . import views

workspace_urlpatterns = [
    path("deliverability", views.Overview.as_view()),
    path("deliverability/policy", views.Policy.as_view()),
    path("deliverability/placement-test", views.PlacementTest.as_view()),
    path("mailboxes/<uuid:mailbox_id>/health", views.MailboxHealth.as_view()),
    path("domains/<uuid:domain_id>/health", views.DomainHealth.as_view()),
    path("domains/<uuid:domain_id>/blocklist-check", views.BlocklistCheck.as_view()),
    path("campaigns/<uuid:campaign_id>/throttle-or-pause", views.ThrottleOrPause.as_view()),
]
