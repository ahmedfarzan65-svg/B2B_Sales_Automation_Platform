from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("leads", v.Leads.as_view()),
    path("leads/status-counts", v.LeadStatusCounts.as_view()),
    path("leads/bulk", v.LeadBulk.as_view()),
    path("leads/merge", v.LeadMerge.as_view()),
    path("leads/export", v.LeadExport.as_view()),
    path("leads/import/preview", v.ImportPreviewView.as_view()),
    path("leads/import/commit", v.ImportCommitView.as_view()),
    path("leads/<uuid:lead_id>", v.LeadDetail.as_view()),
]
