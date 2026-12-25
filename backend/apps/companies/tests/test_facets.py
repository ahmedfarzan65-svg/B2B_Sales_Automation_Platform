from apps.companies import services
from shared.db import workspace_context


def test_facets_have_no_repeats(owner):
    ws = owner.workspace
    with workspace_context(ws.id):
        for name in ("Alpha", "Beta", "Gamma"):
            services.upsert(ws, {"name": name, "domain": f"{name.lower()}.example",
                                 "industry": "Software", "geography": "Pakistan"})
        found = services.facets(ws)
    assert found["industries"] == ["Software"]
    assert found["geographies"] == ["Pakistan"]
