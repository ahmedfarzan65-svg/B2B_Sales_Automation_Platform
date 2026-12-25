from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("ai/config", v.Config.as_view()),
    path("ai/test", v.Test.as_view()),
    path("ai/traces", v.Traces.as_view()),
]
