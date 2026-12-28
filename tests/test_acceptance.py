"""Required acceptance tests for Project 2: Quota Setting, Bayesian Forecasting & Fairness."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.quota.allocation import (
    allocate_weighted_goal,
    compute_original_notebook_benchmark,
    validate_and_normalize_weights,
)
from src.quota.bayesian import compute_probability_of_achievement, summarize_predictive_draws
from src.quota.config import DEFAULT_ALLOCATION_WEIGHTS, PROJECT1_SFE_V1_DIR
from src.quota.data_loader import (
    generate_synthetic_panel,
    load_sfe_v1,
    make_bias_control_fixtures,
)
from src.quota.fairness import run_fairness_diagnostics
from src.quota.features import build_point_in_time_features


def test_two_territory_exact_fixture_510_and_490():
    """Shares A=[0.60, 0.40, 0.50, 0.50], B=complements, goal=1000 -> 510 and 490."""
    df = pd.DataFrame(
        [
            {
                "territory_id": "A",
                "region": "R1",
                "share_historical_sales": 0.60,
                "share_market_potential": 0.40,
                "share_growth_opportunity": 0.50,
                "share_capacity": 0.50,
            },
            {
                "territory_id": "B",
                "region": "R2",
                "share_historical_sales": 0.40,
                "share_market_potential": 0.60,
                "share_growth_opportunity": 0.50,
                "share_capacity": 0.50,
            },
        ]
    )
    out, meta = allocate_weighted_goal(df, total_goal=1000.0, weights=DEFAULT_ALLOCATION_WEIGHTS)
    assert meta["reconciled"] is True
    assert float(out.loc[out["territory_id"] == "A", "target_proposed"].iloc[0]) == pytest.approx(510.0, abs=1e-6)
    assert float(out.loc[out["territory_id"] == "B", "target_proposed"].iloc[0]) == pytest.approx(490.0, abs=1e-6)


def test_probability_draws_exact_075_monotonic_and_interval_ordering():
    """draws=[80, 100, 110, 120], target=100 -> prob=0.75; monotonic & ordered intervals."""
    draws = np.array([80.0, 100.0, 110.0, 120.0])
    assert compute_probability_of_achievement(draws, 100.0) == pytest.approx(0.75, abs=1e-9)

    p_low = compute_probability_of_achievement(draws, 90.0)
    p_mid = compute_probability_of_achievement(draws, 105.0)
    p_hi = compute_probability_of_achievement(draws, 125.0)
    assert p_low >= p_mid >= p_hi

    s = summarize_predictive_draws(draws, target=100.0)
    assert s["pi95_low"] <= s["pi80_low"] <= s["forecast_median"] <= s["pi80_high"] <= s["pi95_high"]


def test_invalid_weights_rejected():
    with pytest.raises(ValueError):
        validate_and_normalize_weights({"historical_sales": 0.5, "market_potential": 0.5, "growth_opportunity": 0.2, "capacity": 0.0})
    with pytest.raises(ValueError):
        validate_and_normalize_weights({"historical_sales": -0.1, "market_potential": 0.5, "growth_opportunity": 0.3, "capacity": 0.3})


def test_zero_factor_redistribution_and_rounding_reconciliation():
    df = pd.DataFrame(
        [
            {"territory_id": "T1", "region": "East", "trailing_4q_avg": 100.0, "market_potential": 200.0, "opportunity_gap": 0.0, "capacity_hours": 100.0},
            {"territory_id": "T2", "region": "East", "trailing_4q_avg": 100.0, "market_potential": 200.0, "opportunity_gap": 0.0, "capacity_hours": 100.0},
            {"territory_id": "T3", "region": "West", "trailing_4q_avg": 100.0, "market_potential": 200.0, "opportunity_gap": 0.0, "capacity_hours": 100.0},
        ]
    )
    out, meta = allocate_weighted_goal(df, total_goal=100.0)
    assert "growth_opportunity" in meta["zero_factors_redistributed"]
    assert meta["reconciled"] is True
    assert float(out["target_proposed"].sum()) == pytest.approx(100.0, abs=1e-6)


def test_overrides_and_infeasible_guardrails():
    df = pd.DataFrame(
        [
            {"territory_id": "T1", "region": "East", "lag_1_sales": 100.0, "trailing_4q_avg": 100.0, "market_potential": 150.0, "opportunity_gap": 50.0, "capacity_hours": 100.0},
            {"territory_id": "T2", "region": "West", "lag_1_sales": 100.0, "trailing_4q_avg": 100.0, "market_potential": 150.0, "opportunity_gap": 50.0, "capacity_hours": 100.0},
        ]
    )
    out, meta = allocate_weighted_goal(df, total_goal=300.0, overrides={"T1": 180.0})
    assert float(out.loc[out["territory_id"] == "T1", "target_proposed"].iloc[0]) == 180.0
    assert float(out.loc[out["territory_id"] == "T2", "target_proposed"].iloc[0]) == 120.0
    assert meta["reconciled"] is True

    with pytest.raises(ValueError, match="Infeasible growth guardrails"):
        allocate_weighted_goal(df, total_goal=500.0, min_growth_pct=-10.0, max_growth_pct=10.0)


def test_no_future_leakage():
    """Mutating future sales (cutoff_quarter and later) must NOT change earlier features or benchmark."""
    ds = generate_synthetic_panel()
    cutoff = "2024-04-01"
    f1 = build_point_in_time_features(ds.territories, ds.territory_period, cutoff_quarter=cutoff)
    b1 = compute_original_notebook_benchmark(f1)

    tp_mut = ds.territory_period.copy()
    future_mask = pd.to_datetime(tp_mut["quarter_start"]) >= pd.Timestamp(cutoff)
    tp_mut.loc[future_mask, "sales"] = tp_mut.loc[future_mask, "sales"] * 99.0

    f2 = build_point_in_time_features(ds.territories, tp_mut, cutoff_quarter=cutoff)
    b2 = compute_original_notebook_benchmark(f2)

    cols = ["territory_id", "lag_1_sales", "trailing_4q_avg", "trailing_8q_avg", "yoy_growth_pct", "opportunity_gap", "benchmark_forecast_raw"]
    pd.testing.assert_frame_equal(b1[cols], b2[cols])


def test_known_bias_and_neutral_fixtures():
    """Known-bias fixture must show North with lowest attainment; neutral fixture must be balanced."""
    bias_df, neutral_df = make_bias_control_fixtures(seed=42)
    res_b = run_fairness_diagnostics(bias_df, group_col="region", target_col="target", actual_col="actual_sales")
    res_n = run_fairness_diagnostics(neutral_df, group_col="region", target_col="target", actual_col="actual_sales")

    # Lowest mean attainment group in known-bias fixture MUST be North
    assert res_b["group_summary"][0]["region"] == "North"
    assert res_b["max_regional_mean_gap_pct"] > 20.0
    # Neutral control fixture has much smaller random noise gap (< 5 pp)
    assert res_n["max_regional_mean_gap_pct"] < 6.0


def test_new_territory_and_missing_quarter_handled():
    ds = generate_synthetic_panel()
    new_t = pd.concat([ds.territories, pd.DataFrame([{"territory_id": "T999", "region": "West"}])], ignore_index=True)
    feats = build_point_in_time_features(new_t, ds.territory_period, cutoff_quarter="2024-10-01")
    row = feats[feats["territory_id"] == "T999"].iloc[0]
    assert bool(row["is_new_territory"]) is True
    assert bool(row["is_zero_capacity"]) is True


def test_project1_sfe_v1_integration():
    """Verify seamless import of Project 1's exported sfe_v1 dataset when sibling repo exists."""
    if not (PROJECT1_SFE_V1_DIR / "territory_period.csv").exists():
        pytest.skip("Project 1 sfe_v1 export not found")
    ds = load_sfe_v1(PROJECT1_SFE_V1_DIR)
    assert ds.source_mode == "sfe_v1_project1"
    assert len(ds.territories) == 50
    assert len(ds.territory_period) == 800
    assert ds.manifest["schema_version"] == "sfe_v1"
    assert ds.territory_period["assigned_target"].isna().all()
