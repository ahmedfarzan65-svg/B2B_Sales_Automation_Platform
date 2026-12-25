from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("analytics/overview", v.Overview.as_view()),
    path("analytics/campaigns", v.Campaigns.as_view()),
    path("analytics/funnel", v.Funnel.as_view()),
    path("analytics/breakdowns", v.Breakdowns.as_view()),
    path("analytics/experiments", v.Experiments.as_view()),
    path("analytics/costs", v.UnitCosts.as_view()),
    path("analytics/export", v.Export.as_view()),
    path("analytics/dashboard", v.Dashboard.as_view()),
]
