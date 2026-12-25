from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("pipelines", v.Pipelines.as_view()),
    path("pipelines/<uuid:pipeline_id>", v.PipelineDetail.as_view()),
    path("pipelines/<uuid:pipeline_id>/stages", v.Stages.as_view()),
    path("pipelines/<uuid:pipeline_id>/reorder", v.StageOrder.as_view()),
    path("stages/<uuid:stage_id>", v.StageDetail.as_view()),
    path("deals", v.Deals.as_view()),
    path("deals/<uuid:deal_id>", v.DealDetail.as_view()),
    path("deals/<uuid:deal_id>/stage", v.DealStage.as_view()),
    path("deals/<uuid:deal_id>/merge", v.DealMerge.as_view()),
    path("forecast", v.Forecast.as_view()),
    path("tasks", v.Tasks.as_view()),
    path("tasks/<uuid:task_id>", v.TaskDetail.as_view()),
    path("tasks/<uuid:task_id>/complete", v.TaskComplete.as_view()),
    path("timeline/<str:entity_type>/<uuid:entity_id>", v.Timeline.as_view()),
    path("notes", v.Notes.as_view()),
    path("notes/<uuid:note_id>", v.NoteDetail.as_view()),
    path("lead-scoring", v.LeadScoring.as_view()),
    path("automations", v.AutomationRules.as_view()),
    path("automations/<uuid:rule_id>", v.AutomationRuleDetail.as_view()),
]
