from django.urls import path

from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("companies", v.Companies.as_view()),
    path("companies/search", v.Companies.as_view()),
    path("companies/facets", v.CompanyFacets.as_view()),
    path("companies/duplicates", v.CompanyDuplicates.as_view()),
    path("companies/merge", v.CompanyMerge.as_view()),
    path("companies/export", v.CompanyExport.as_view()),
    path("companies/import", v.CompanyImport.as_view()),
    path("companies/<uuid:company_id>", v.CompanyDetail.as_view()),
    path("companies/<uuid:company_id>/provenance", v.CompanyProvenance.as_view()),
    path("custom-fields", v.CustomFields.as_view()),
    path("custom-fields/<uuid:field_id>", v.CustomFieldDetail.as_view()),
]
