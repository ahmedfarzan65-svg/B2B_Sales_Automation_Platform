from django.apps import AppConfig
from django.db.models.signals import post_delete


def _contact_deleted(sender, instance, **kwargs):
    from .services import erase_contact
    erase_contact(instance.workspace_id, instance.id)


class CrmConfig(AppConfig):
    name = "apps.crm"
    label = "crm"

    def ready(self):
        post_delete.connect(_contact_deleted, sender="contacts.Contact", dispatch_uid="crm.erase_contact")
