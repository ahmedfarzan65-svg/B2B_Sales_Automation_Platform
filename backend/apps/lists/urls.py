from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("lists", v.Lists.as_view()),
    path("lists/<uuid:list_id>", v.ListDetail.as_view()),
    path("lists/<uuid:list_id>/leads", v.ListLeads.as_view()),
    path("lists/<uuid:list_id>/items", v.ListItems.as_view()),
    path("lists/<uuid:list_id>/bulk-actions", v.ListBulkActions.as_view()),
    path("lists/<uuid:list_id>/export", v.ListExport.as_view()),
]
