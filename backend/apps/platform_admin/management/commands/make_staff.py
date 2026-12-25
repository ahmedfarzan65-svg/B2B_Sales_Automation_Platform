"""Grant (or revoke) platform console access: `manage.py make_staff <email> [--role operator] [--revoke]`."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.platform_admin.models import PlatformStaffMembership


class Command(BaseCommand):
    help = "Give an existing user access to the platform console."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--role", choices=["admin", "operator"], default="admin")
        parser.add_argument("--revoke", action="store_true")

    def handle(self, *args, email, role, revoke, **kw):
        from apps.audit.services import record
        user = get_user_model().objects.filter(email__iexact=email.strip()).first()
        if user is None:
            raise CommandError("No user with that email. Register the account first.")
        status = "revoked" if revoke else "active"
        PlatformStaffMembership.objects.update_or_create(user=user, defaults={"staff_role": role,
                                                                              "status": status})
        record(None, None, "platform.staff.revoked" if revoke else "platform.staff.granted", user,
               {"role": role})
        self.stdout.write(f"{user.email}: {role}, {status}")
