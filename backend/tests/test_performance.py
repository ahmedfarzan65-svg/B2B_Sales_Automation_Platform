"""NFR-PERF-01/02 benchmark: in-process API latency over 10,000 leads.

Opt-in because it takes a while:  PF_BENCH=1 pytest tests/test_performance.py
Writes docs/evidence/perf-api.json. It measures the API and database, not network or browser rendering.
"""
import json
import os
import platform
import statistics
import time
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection

pytestmark = [pytest.mark.django_db,
              pytest.mark.skipif(os.environ.get("PF_BENCH") != "1", reason="set PF_BENCH=1 to benchmark")]

ROWS, SAMPLES = 10_000, 60
ENDPOINTS = ("leads?page_size=200", "leads?page=40&page_size=200", "leads?q=person12", "leads?ordering=company",
             "contacts?page_size=200", "companies?page_size=200", "analytics/overview")


def test_ten_thousand_rows_stay_within_budget(owner):
    lines = ["first_name,last_name,email,company_name,company_domain,industry,job_title"]
    lines += [f"Person{i},Bench,person{i}@co{i % 2000}.example,Company {i % 2000},co{i % 2000}.example,Software,CTO"
              for i in range(ROWS)]
    upload = SimpleUploadedFile("bench.csv", "\n".join(lines).encode(), content_type="text/csv")
    started = time.perf_counter()
    preview = owner.client.post(owner.url("leads/import/preview"), {"file": upload}, format="multipart")
    commit = owner.post("leads/import/commit", {"preview_id": preview.json()["data"]["preview_id"]})
    assert commit.json()["data"]["created_leads"] == ROWS
    with connection.cursor() as cur:  # autovacuum does this in a real database, never inside a test transaction
        cur.execute("ANALYZE lead, contact, company")
    report = {"rows": ROWS, "samples_per_endpoint": SAMPLES, "import_seconds": round(time.perf_counter() - started, 1),
              "hardware": {"os": platform.platform(), "cpu": platform.processor(), "logical_cpus": os.cpu_count()},
              "scope": "in-process, single client, no network or browser rendering; planner statistics refreshed", "endpoints_ms": {}}
    for path in ENDPOINTS:
        times = []
        for _ in range(SAMPLES):
            begin = time.perf_counter()
            response = owner.client.get(owner.url(path))
            times.append((time.perf_counter() - begin) * 1000)
            assert response.status_code == 200, path
        cuts = statistics.quantiles(times, n=100)
        report["endpoints_ms"][path] = {"p50": round(cuts[49], 1), "p95": round(cuts[94], 1), "p99": round(cuts[98], 1)}
    target = Path(__file__).resolve().parents[2] / "docs" / "evidence" / "perf-api.json"
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    slow = {p: v["p95"] for p, v in report["endpoints_ms"].items() if v["p95"] >= 500}
    assert not slow, slow
