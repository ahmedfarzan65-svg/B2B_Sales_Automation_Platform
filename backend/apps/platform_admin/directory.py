"""Platform-wide lookups that no module service offers yet.

Platform staff need every workspace (not only active ones), abuse flags. The owning
modules expose no service for these, so they are resolved through the app registry here, in one place.
ponytail: replace with tenancy/compliance service functions once those exist.
"""
from django.apps import apps


def workspaces():
    return apps.get_model("tenancy", "Workspace").objects.exclude(status="deleted")


def memberships():
    return apps.get_model("tenancy", "WorkspaceMembership").objects.filter(status="active")


def abuse_flags():
    return apps.get_model("compliance", "AbuseFlag").objects
