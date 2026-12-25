"""Seed plans. (Row level security lives in shared/security.py and runs after every migrate.)"""
from django.db import migrations

PLANS = [
    ("free", "Free", 0, {"emails": 1500, "enrichment_usd": 10, "ai_tokens": 200000, "mailboxes": 2, "members": 5}),
    ("growth", "Growth", 79, {"emails": 30000, "enrichment_usd": 150, "ai_tokens": 3000000, "mailboxes": 10,
                              "members": 25}),
    ("scale", "Scale", 249, {"emails": 3000000, "enrichment_usd": 1000, "ai_tokens": 20000000, "mailboxes": 500,
                             "members": 200}),
]


def seed_plans(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code, name, price, ent in PLANS:
        Plan.objects.update_or_create(code=code, defaults={"name": name, "price_monthly": price,
                                                           "entitlements": ent})


class Migration(migrations.Migration):
    dependencies = [("shared", "0001_initial"), ("billing", "0001_initial")]
    operations = [migrations.RunPython(seed_plans, migrations.RunPython.noop)]
