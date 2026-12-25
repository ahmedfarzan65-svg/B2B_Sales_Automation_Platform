from django.urls import path

from . import views

urlpatterns = [
    path("public/unsubscribe/<str:token>", views.Unsubscribe.as_view()),
    path("platform/domain-blocks", views.DomainBlocks.as_view()),
    path("platform/domain-blocks/<uuid:block_id>", views.DomainBlockDetail.as_view()),
    path("platform/suppressions", views.GlobalSuppressions.as_view()),
    path("platform/suppressions/<uuid:entry_id>", views.GlobalSuppressionDetail.as_view()),
]
workspace_urlpatterns = [
    path("suppressions", views.Suppressions.as_view()),
    path("suppressions/import", views.SuppressionImport.as_view()),
    path("suppressions/export", views.SuppressionExport.as_view()),
    path("suppressions/<uuid:entry_id>", views.SuppressionDetail.as_view()),
    path("contacts/<uuid:contact_id>/unsubscribe", views.ContactUnsubscribe.as_view()),
    path("privacy/requests", views.PrivacyRequests.as_view()),
    path("privacy/requests/<uuid:request_id>", views.PrivacyRequestDetail.as_view()),
    path("abuse-flags", views.AbuseFlags.as_view()),
]
