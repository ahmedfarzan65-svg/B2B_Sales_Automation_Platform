from django.apps import AppConfig, apps
from django.db import connections
from django.db.models.signals import post_migrate


def secure(sender, using, **kwargs):
    from .security import apply_security
    apply_security(apps, connections[using])


class SharedConfig(AppConfig):
    name = "shared"
    label = "shared"

    def ready(self):
        post_migrate.connect(secure, sender=self)
