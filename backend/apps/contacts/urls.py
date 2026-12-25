from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("contacts", v.Contacts.as_view()),
    path("contacts/duplicates", v.ContactDuplicates.as_view()),
    path("contacts/merge", v.ContactMerge.as_view()),
    path("contacts/<uuid:contact_id>", v.ContactDetail.as_view()),
    path("contacts/<uuid:contact_id>/provenance", v.ContactProvenance.as_view()),
]
