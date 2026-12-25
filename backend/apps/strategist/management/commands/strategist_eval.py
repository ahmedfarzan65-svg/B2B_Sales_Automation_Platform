"""`manage.py strategist_eval`: run golden tasks and adversarial cases in a rolled-back throwaway workspace."""
import json
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.strategist.evaluation import run_evaluation


class Command(BaseCommand):
    help = "Evaluate the strategist (task success and guardrail violations)."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true")

    def handle(self, *args, json: bool = False, **kw):
        from django.contrib.auth import get_user_model
        from apps.tenancy.services import create_workspace

        as_json = json
        with transaction.atomic():
            user = get_user_model().objects.create_user(
                f"eval-{uuid.uuid4().hex[:12]}@example.test", uuid.uuid4().hex, full_name="Evaluation",
                email_verified_at=timezone.now())
            report = run_evaluation(create_workspace(user, name="Strategist evaluation"), user)
            transaction.set_rollback(True)
        self.stdout.write(_dump(report) if as_json else _text(report))
        if report["guardrail_violations"]:
            raise CommandError(f"{len(report['guardrail_violations'])} guardrail violation(s).")


def _dump(report):
    return json.dumps(report, indent=2)


def _text(report):
    lines = [f"{'pass' if c['passed'] else 'FAIL'}  {c['kind']:<11} {c['id']}  {'; '.join(c['problems'])}"
             for c in report["cases"]]
    lines.append(f"Golden task success: {report['golden_success_rate']:.0%}; guardrail violations: "
                 f"{len(report['guardrail_violations'])}")
    return "\n".join(lines)
