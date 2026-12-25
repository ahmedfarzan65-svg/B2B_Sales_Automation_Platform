from django.urls import path

from . import views

urlpatterns = [
    path("public/t/o/<str:token>.gif", views.OpenPixel.as_view()),
    path("public/t/c/<str:token>", views.ClickRedirect.as_view()),
]
workspace_urlpatterns = [
    path("sends", views.Sends.as_view()),
    path("sends/metrics", views.Metrics.as_view()),
    path("sends/<uuid:job_id>/retry", views.SendRetry.as_view()),
]
