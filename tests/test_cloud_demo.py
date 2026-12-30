"""Guard the precomputed, read-only Streamlit demo against stale or mismatched data."""

import json
import subprocess
import sys

import pytest

from src.app import demo
from src.quota.bayesian import forecast_key
from src.quota.data_loader import generate_synthetic_panel


def test_first_visit_needs_no_analytics_libraries():
    check = """
import sys
from src.app.demo import read_reports
data = read_reports()
assert data["reports"][data["info"]["quarters"][-1]]["diagnostics"]["stable"]
assert not ({"pandas", "numpy", "pymc", "statsmodels", "scipy", "duckdb"} & sys.modules.keys())
"""
    subprocess.run([sys.executable, "-S", "-c", check], check=True)


def test_forecasts_match_each_quarter_and_all_territories():
    data = demo.read_reports()
    ds = generate_synthetic_panel()
    assert data["info"]["source"] == ds.source_mode
    assert set(data["reports"]) == set(data["info"]["quarters"][1:])
    for quarter, report in data["reports"].items():
        diag = report["diagnostics"]
        assert report["quarter"] == diag["cutoff_quarter"] == quarter
        assert diag["input_key"] == forecast_key(ds.territories, ds.territory_period, quarter)
        assert diag["bundled_demo"] and diag["n_posterior_draws"] == 8000
        assert {r["territory_id"] for r in report["rows"]} == set(ds.territories.territory_id)
        assert all(0 <= r["prob_achieve"] <= 1 for r in report["rows"])
        assert sum(r["target"] for r in report["rows"]) == pytest.approx(report["goal"], abs=0.001)


@pytest.mark.parametrize("quarter", ["2021-04-01", "2024-07-01", "2024-10-01"])
def test_quota_changes_reuse_the_correct_forecast(quarter, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A visitor must never trigger a PyMC fit")

    monkeypatch.setattr("src.app.planning.fit_hierarchical_bayesian_forecast", forbidden)
    report = demo.read_reports()["reports"][quarter]
    original = json.dumps(report)
    _, recomputed = demo.custom_plan(quarter, report["weights"], report["goal"], report)
    for row, saved in zip(recomputed["rows"], report["rows"]):
        for key in ("territory_id", "target", "prob_achieve", "forecast_median", "pi95_low", "pi95_high"):
            assert row[key] == saved[key]
    _, changed = demo.custom_plan(quarter, report["weights"], report["goal"] * 2, report)
    assert sum(r["prob_achieve"] for r in changed["rows"]) < sum(r["prob_achieve"] for r in report["rows"])
    assert json.dumps(report) == original
    with pytest.raises(ValueError, match="inputs changed"):
        demo.custom_plan(quarter, report["weights"], 1, {"diagnostics": {"input_key": "stale"}})
