"""Integration tests for Project 2 FastAPI endpoints, assistant routing, and importer."""

from __future__ import annotations

import pandas as pd
from fastapi.testclient import TestClient

from src.api.main import app
from src.quota.data_loader import propose_period_mapping, validate_imported_period


def test_api_endpoints_and_assistant():
    client = TestClient(app)

    r_h = client.get("/health")
    assert r_h.status_code == 200
    assert r_h.json()["status"] == "ok"

    r_a = client.post("/allocate", json={"cutoff_quarter": "2024-10-01"})
    assert r_a.status_code == 200
    assert r_a.json()["meta"]["reconciled"] is True

    # Invalid weights -> 400
    r_bad = client.post(
        "/allocate",
        json={
            "cutoff_quarter": "2024-10-01",
            "weights": {"historical_sales": 0.9, "market_potential": 0.9, "growth_opportunity": 0.0, "capacity": 0.0},
        },
    )
    assert r_bad.status_code == 400

    r_f = client.post("/fairness", json={"cutoff_quarter": "2024-10-01"})
    assert r_f.status_code == 200
    assert r_f.json()["fairness"]["status"] == "OK"

    r_b = client.post("/backtest", json={"min_train_quarters": 8})
    assert r_b.status_code == 200
    assert r_b.json()["status"] == "OK"

    for q in [
        "Which territories have the hardest targets?",
        "Which regions repeatedly miss targets?",
        "How is previous sales volume associated with attainment?",
        "What changes if market potential gets 40% weight?",
        "Which targets warrant review?",
    ]:
        r_i = client.post("/insights", json={"question": q, "cutoff_quarter": "2024-10-01"})
        assert r_i.status_code == 200
        assert r_i.json()["supported"] is True

    r_unsup = client.post("/insights", json={"question": "What is the weather tomorrow?"})
    assert r_unsup.status_code == 200
    assert r_unsup.json()["supported"] is False


def test_importer_aliases_and_rejects():
    df = pd.DataFrame(
        {
            "terr_id": ["T001", "T001", "T002"],
            "period_start": ["2024-01-01", "2024-01-01", "not-a-date"],
            "revenue_usd": [1000, 1000, -5],
        }
    )
    prop = propose_period_mapping(df)
    assert prop["alias_matches"]["terr_id"] == "territory_id"
    mapping = {**prop["exact_matches"], **prop["alias_matches"]}
    res = validate_imported_period(df, mapping)
    assert res["summary"]["accepted_rows"] == 1
    assert res["summary"]["rejected_rows"] == 2
