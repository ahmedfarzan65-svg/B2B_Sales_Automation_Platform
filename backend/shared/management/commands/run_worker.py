"""Redis-free worker for local use: `python manage.py run_worker`. Production uses Celery."""
import time

from django.core.management.base import BaseCommand

from shared.scheduler import run_housekeeping, run_tick


class Command(BaseCommand):
    help = "Process outbox events, due sends and scheduled jobs."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--interval", type=float, default=5.0)

    def handle(self, *args, once=False, interval=5.0, **kw):
        last_hour = 0.0
        while True:
            totals = run_tick()
            if time.monotonic() - last_hour > 3600:
                run_housekeeping()
                last_hour = time.monotonic()
            if once:
                self.stdout.write(str(totals))
                return
            time.sleep(interval)
