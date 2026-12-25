from django.urls import path

from . import views as v

urlpatterns = [
    path("platform/me", v.Me.as_view()),
    path("platform/workspaces", v.Workspaces.as_view()),
    path("platform/workspaces/<uuid:workspace_id>", v.WorkspaceDetail.as_view()),
    path("platform/workspaces/<uuid:workspace_id>/<str:action>", v.Suspend.as_view()),
    path("platform/feature-flags", v.Flags.as_view()),
    path("platform/health", v.Health.as_view()),
    path("platform/failed-jobs", v.FailedJobs.as_view()),
    path("platform/failed-jobs/<uuid:job_id>/retry", v.RetryJob.as_view()),
    path("platform/alerts", v.Alerts.as_view()),
    path("platform/alerts/<uuid:alert_id>/resolve", v.ResolveAlert.as_view()),
    path("platform/kill-switch", v.KillSwitch.as_view()),
    path("platform/abuse-flags", v.AbuseFlags.as_view()),
    path("platform/abuse-flags/<uuid:flag_id>", v.AbuseFlagDetail.as_view()),
]
