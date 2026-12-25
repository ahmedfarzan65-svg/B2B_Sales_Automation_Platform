from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("strategist/runs", v.Runs.as_view()),
    path("strategist/runs/<uuid:run_id>", v.RunDetail.as_view()),
    path("strategist/runs/<uuid:run_id>/rating", v.RunRating.as_view()),
    path("strategist/tools", v.Tools.as_view()),
    path("strategist/settings", v.Settings.as_view()),
    path("strategist/knowledge", v.Documents.as_view()),
    path("strategist/knowledge/<uuid:document_id>", v.DocumentDetail.as_view()),
    path("strategist/workflow-suggestions", v.WorkflowSuggestions.as_view()),
    path("strategist/evaluation", v.Evaluation.as_view()),
    path("approvals", v.Approvals.as_view()),
    path("approvals/<uuid:approval_id>/<str:decision>", v.Decision.as_view()),
    path("actions", v.Actions.as_view()),
    path("actions/<uuid:action_id>/undo", v.Undo.as_view()),
]
