import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
app = Celery("prospectflow")
app.config_from_object("django.conf:settings", namespace="CELERY")


@app.task(name="config.celery.tick")
def tick():
    from shared.scheduler import run_tick
    return run_tick()


@app.task(name="config.celery.housekeeping")
def housekeeping():
    from shared.scheduler import run_housekeeping
    return run_housekeeping()
