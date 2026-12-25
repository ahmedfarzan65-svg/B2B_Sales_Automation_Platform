from django.urls import path

from . import views

_canned = views.CannedReplies.as_view({"get": "list", "post": "create"})
_one = views.CannedReplies.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"})

workspace_urlpatterns = [
    path("inbox/threads", views.Threads.as_view()),
    path("inbox/counts", views.Counts.as_view()),
    path("inbox/threads/<uuid:thread_id>", views.ThreadDetail.as_view()),
    path("inbox/canned-replies", _canned),
    path("inbox/canned-replies/<uuid:pk>", _one),
    path("threads/<uuid:thread_id>/reply", views.ThreadReply.as_view()),
    path("threads/<uuid:thread_id>/draft-reply", views.ThreadDraft.as_view()),
    path("threads/<uuid:thread_id>/assign", views.ThreadAssign.as_view()),
    path("threads/<uuid:thread_id>/classify-review", views.ThreadReview.as_view()),
    path("threads/<uuid:thread_id>/snooze", views.ThreadSnooze.as_view()),
    path("dev/simulate", views.Simulate.as_view()),
]
