from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("icps", v.ICPs.as_view()),
    path("icps/generate", v.ICPGenerate.as_view()),
    path("icp-jobs/<uuid:job_id>", v.ICPJobDetail.as_view()),
    path("icps/<uuid:icp_id>", v.ICPDetail.as_view()),
    path("icps/<uuid:icp_id>/versions", v.ICPVersions.as_view()),
    path("icps/<uuid:icp_id>/versions/compare", v.ICPCompare.as_view()),
    path("icps/<uuid:icp_id>/score", v.ICPScore.as_view()),
    path("icps/<uuid:icp_id>/scores", v.ICPScores.as_view()),
    path("icps/<uuid:icp_id>/seeds", v.ICPSeeds.as_view()),
    path("icps/<uuid:icp_id>/refresh", v.ICPRefresh.as_view()),
    path("icps/<uuid:icp_id>/personas", v.ICPPersonas.as_view()),
    path("icps/<uuid:icp_id>/market-preview", v.ICPMarket.as_view()),
    path("lookalikes", v.Lookalikes.as_view()),
    path("companies/lookalikes", v.Lookalikes.as_view()),
]
