"""RQ1 to RQ4 reproducibility run on synthetic fixtures (NFR-DEP-02).

    python manage.py evaluate_research --seed 7 --output var/research.json
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand

from apps.crm.services import evaluate_lead_scoring
from apps.enrichment.research import evaluate_enrichment, evaluate_ranking
from apps.icp.services import research_versions
from apps.inbox.services import evaluate_classifier


class Command(BaseCommand):
    help = "Evaluate ICP ranking, enrichment ordering, lead scoring and reply classification."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=7)
        parser.add_argument("--candidates", type=int, default=200)
        parser.add_argument("--records", type=int, default=2000)
        parser.add_argument("--output")

    def handle(self, *args, **options):
        report = {
            "data": "synthetic fixtures", "seed": options["seed"], "versions": research_versions(),
            "rq1_icp_ranking": evaluate_ranking(options["candidates"], options["seed"]),
            "rq2_enrichment_order": evaluate_enrichment(options["records"], options["seed"]),
            "rq3_lead_scoring": evaluate_lead_scoring(options["seed"]),
            "rq4_reply_classification": evaluate_classifier(),
        }
        text = json.dumps(report, indent=2, sort_keys=True)
        if options["output"]:
            Path(options["output"]).write_text(text, encoding="utf-8")
        self.stdout.write(text)
