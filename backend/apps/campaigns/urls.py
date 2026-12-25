from django.urls import path

from . import views

_templates = views.Templates.as_view({"get": "list", "post": "create"})
_template = views.Templates.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"})

workspace_urlpatterns = [
    path("campaigns", views.Campaigns.as_view()),
    path("campaigns/summaries", views.CampaignSummaries.as_view()),
    path("campaigns/test-send", views.TestSend.as_view()),
    path("campaigns/<uuid:campaign_id>", views.CampaignDetail.as_view()),
    path("campaigns/<uuid:campaign_id>/validate", views.CampaignValidate.as_view()),
    path("campaigns/<uuid:campaign_id>/dry-run", views.CampaignDryRun.as_view()),
    path("campaigns/<uuid:campaign_id>/schedule", views.CampaignSchedule.as_view()),
    path("campaigns/<uuid:campaign_id>/enrollments", views.CampaignEnrollments.as_view()),
    path("campaigns/<uuid:campaign_id>/stats", views.CampaignStats.as_view()),
    *[path(f"campaigns/<uuid:campaign_id>/{a}", views.CampaignAction.as_view(), {"action": a})
      for a in ("pause", "resume", "archive")],
    path("templates", _templates),
    path("templates/preview", views.TemplatePreview.as_view()),
    path("templates/<uuid:pk>", _template),
    path("copywriter/draft", views.CopywriterDraft.as_view()),
]
