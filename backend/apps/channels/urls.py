from django.urls import path

from . import views

urlpatterns = [path("public/twilio/<uuid:ws_id>/inbound", views.TwilioInbound.as_view())]
workspace_urlpatterns = [
    path("consents", views.ConsentList.as_view()),
    path("contacts/<uuid:contact_id>/consent", views.Consent.as_view()),
    path("contacts/<uuid:contact_id>/channel-log", views.ChannelLog.as_view()),
    path("sms/send", views.SMSSend.as_view()),
    path("channel-tasks", views.ChannelTasks.as_view()),
    path("channel-tasks/notes", views.ChannelNote.as_view()),
]
