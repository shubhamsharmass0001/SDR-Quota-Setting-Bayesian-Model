"""Dashboard contracts, independent of the Streamlit server and local model cache."""

import base64
import json

import pytest

from src.app.planning import build_plan, validate_preview
from src.quota.config import WEIGHT_PRESETS
from src.quota.data_loader import generate_synthetic_panel


def test_plan_browsing_does_not_fit_or_reuse_another_quarter(monkeypatch, tmp_path):
    from src.quota.bayesian import fit_hierarchical_bayesian_forecast

    def empty_cache(*args, **kwargs):
        assert kwargs["cache_only"]
        return fit_hierarchical_bayesian_forecast(*args, cache_dir=tmp_path, **kwargs)

    monkeypatch.setattr("src.app.planning.fit_hierarchical_bayesian_forecast", empty_cache)
    _, plan = build_plan(generate_synthetic_panel(), "2023-10-01",
                         WEIGHT_PRESETS["equal_weight"], goal=3100000.12)
    assert plan["diagnostics"]["status"] == "NOT_RUN"
    assert all(r["quarter_start"] == "2023-10-01" for r in plan["rows"])
    assert sum(r["target"] for r in plan["rows"]) == pytest.approx(plan["goal"], abs=0.001)
    assert plan["allocation"]["reconciled"]
    json.dumps(plan, allow_nan=False)


def test_validation_preview_with_alias_columns():
    contents = b"terr_id,period_start,revenue\nT001,2024-10-01,10\nT001,2024-10-01,11"
    result = validate_preview({"name": "sales.csv", "file": base64.b64encode(contents).decode()})
    assert result["summary"]["accepted_rows"] == 1
    assert "Duplicate" in result["rejected"][0]["_reject_reason"]


def test_demo_uses_verified_draws_for_matching_inputs_only(monkeypatch, tmp_path):
    from src.quota.bayesian import fit_hierarchical_bayesian_forecast

    def isolated_cache(*args, **kwargs):
        assert kwargs["cache_only"]
        kwargs.setdefault("cache_dir", tmp_path)
        return fit_hierarchical_bayesian_forecast(*args, **kwargs)

    monkeypatch.setattr("src.app.planning.fit_hierarchical_bayesian_forecast", isolated_cache)
    ds = generate_synthetic_panel()
    _, plan = build_plan(ds, "2024-10-01", WEIGHT_PRESETS["equal_weight"])
    assert plan["diagnostics"]["bundled_demo"]
    assert plan["diagnostics"]["stable"]
    assert all(0 <= r["prob_achieve"] <= 1 for r in plan["rows"])

    ds.territory_period.loc[0, "sales"] += 100
    _, changed = build_plan(ds, "2024-10-01", WEIGHT_PRESETS["equal_weight"])
    assert changed["diagnostics"]["status"] == "NOT_RUN"
