from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("provider-credentials", v.Credentials.as_view()),
    path("provider-credentials/<uuid:credential_id>", v.CredentialDetail.as_view()),
    path("enrichment/providers", v.Providers.as_view()),
    path("enrichment/estimate", v.Estimate.as_view()),
    path("enrichment/runs", v.Runs.as_view()),
    path("enrichment/runs/<uuid:run_id>", v.RunDetail.as_view()),
    path("enrichment/runs/<uuid:run_id>/results", v.RunResults.as_view()),
    path("enrichment/runs/<uuid:run_id>/cancel", v.RunCancel.as_view()),
    path("enrichment/stats", v.Stats.as_view()),
    path("enrichment/verify", v.Verify.as_view()),
    path("enrichment/columns", v.Columns.as_view()),
    path("enrichment/columns/<uuid:column_id>", v.ColumnDetail.as_view()),
    path("enrichment/columns/<uuid:column_id>/run", v.ColumnRun.as_view()),
    path("enrichment/grid", v.Grid.as_view()),
]
