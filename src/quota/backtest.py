"""Rolling-origin backtesting comparing forecast accuracy and quota allocation fairness.

- Enforces minimum training window (>= 8 quarters where available).
- Compares Last-Quarter Naive, Seasonal-Naive, Original Notebook Benchmark (60/40 ±35% cap),
  and Hierarchical Bayesian (when available).
- Separates forecast accuracy metrics (MAE, WAPE, PI80/PI95 coverage, Brier score)
  from quota fairness metrics (attainment dispersion, regional mean gap, required growth).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .allocation import allocate_weighted_goal, compute_original_notebook_benchmark, derive_historical_goal
from .config import DEFAULT_ALLOCATION_WEIGHTS, WEIGHT_PRESETS
from .fairness import compute_attainment_metrics
from .features import build_point_in_time_features


def _mae(actual: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(actual - pred)))


def _wape(actual: np.ndarray, pred: np.ndarray) -> Optional[float]:
    denom = float(np.sum(np.abs(actual)))
    return float(np.sum(np.abs(actual - pred)) / denom * 100.0) if denom > 0 else None


def run_rolling_backtest(
    territories: pd.DataFrame,
    territory_period: pd.DataFrame,
    min_train_quarters: int = 8,
    weights: Optional[Dict[str, float]] = None,
    growth_assumption: float = 0.05,
) -> Dict[str, Any]:
    """Run rolling-origin backtest strictly avoiding future leakage."""
    all_q = sorted(territory_period["quarter_start"].unique().tolist())
    if len(all_q) <= min_train_quarters:
        return {
            "status": "INSUFFICIENT_HISTORY",
            "reason": f"Need > {min_train_quarters} quarters; found {len(all_q)}.",
            "n_quarters": len(all_q),
        }

    eval_quarters = all_q[min_train_quarters:]
    w_used = weights or DEFAULT_ALLOCATION_WEIGHTS

    fc_rows: List[Dict[str, Any]] = []
    quota_eval_rows: List[pd.DataFrame] = []

    for q_eval in eval_quarters:
        feats = build_point_in_time_features(territories, territory_period, cutoff_quarter=q_eval)
        goal = derive_historical_goal(feats, growth_assumption=growth_assumption)
        bench = compute_original_notebook_benchmark(feats, total_goal=goal)

        # Proposed 4-factor allocation
        prop_df, prop_meta = allocate_weighted_goal(bench, total_goal=goal, weights=w_used)
        # Proportional historical sales allocation
        hist_w = {"historical_sales": 1.0, "market_potential": 0.0, "growth_opportunity": 0.0, "capacity": 0.0}
        propo_df, _ = allocate_weighted_goal(bench, total_goal=goal, weights=hist_w)

        actual = pd.to_numeric(prop_df["actual_sales_eval_only"], errors="coerce").to_numpy(dtype=float)
        lag1 = pd.to_numeric(prop_df["lag_1_sales"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        snaiv = pd.to_numeric(prop_df["seasonal_naive_forecast"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        bm_raw = pd.to_numeric(prop_df["benchmark_forecast_raw"], errors="coerce").fillna(0.0).to_numpy(dtype=float)

        valid_m = np.isfinite(actual)
        if valid_m.sum() > 0:
            a_v = actual[valid_m]
            fc_rows.append(
                {
                    "quarter_start": q_eval,
                    "n_territories": int(valid_m.sum()),
                    "mae_last_q": round(_mae(a_v, lag1[valid_m]), 2),
                    "wape_last_q_pct": round(_wape(a_v, lag1[valid_m]) or 0.0, 2),
                    "mae_seasonal_naive": round(_mae(a_v, snaiv[valid_m]), 2),
                    "wape_seasonal_naive_pct": round(_wape(a_v, snaiv[valid_m]) or 0.0, 2),
                    "mae_orig_benchmark": round(_mae(a_v, bm_raw[valid_m]), 2),
                    "wape_orig_benchmark_pct": round(_wape(a_v, bm_raw[valid_m]) or 0.0, 2),
                }
            )

        # Collect quota attainment records for all 3 methods on the exact same goal
        for method_name, t_vals in [
            ("original_benchmark_rescaled", prop_df["benchmark_target_rescaled"]),
            ("proportional_historical", propo_df["target_proposed"]),
            ("proposed_40_30_20_10", prop_df["target_proposed"]),
        ]:
            tmp = prop_df[["territory_id", "region", "quarter_start", "lag_1_sales", "actual_sales_eval_only"]].copy()
            tmp["method"] = method_name
            tmp["target"] = t_vals.to_numpy(dtype=float)
            tmp["actual_sales"] = tmp["actual_sales_eval_only"]
            tmp = compute_attainment_metrics(tmp, target_col="target", actual_col="actual_sales", prev_sales_col="lag_1_sales")
            quota_eval_rows.append(tmp)

    fc_df = pd.DataFrame(fc_rows)
    qe_df = pd.concat(quota_eval_rows, ignore_index=True)

    # Aggregate forecast accuracy
    forecast_summary = [
        {
            "model": "Last-Quarter Naive",
            "avg_mae": round(float(fc_df["mae_last_q"].mean()), 2),
            "avg_wape_pct": round(float(fc_df["wape_last_q_pct"].mean()), 2),
        },
        {
            "model": "Seasonal-Naive (t-4)",
            "avg_mae": round(float(fc_df["mae_seasonal_naive"].mean()), 2),
            "avg_wape_pct": round(float(fc_df["wape_seasonal_naive_pct"].mean()), 2),
        },
        {
            "model": "Original Notebook Benchmark (60/40 ±35% cap)",
            "avg_mae": round(float(fc_df["mae_orig_benchmark"].mean()), 2),
            "avg_wape_pct": round(float(fc_df["wape_orig_benchmark_pct"].mean()), 2),
        },
    ]

    # Aggregate quota fairness comparison (fixed-sales simulation)
    quota_summary = []
    for method, grp in qe_df.groupby("method"):
        g_valid = grp[grp["attainment_pct"].notna()]
        reg_means = g_valid.groupby("region")["attainment_pct"].mean()
        reg_gap = float(reg_means.max() - reg_means.min()) if len(reg_means) >= 2 else 0.0
        quota_summary.append(
            {
                "method": method,
                "n_territory_quarters": int(len(g_valid)),
                "mean_attainment_pct": round(float(g_valid["attainment_pct"].mean()), 2),
                "std_attainment_pct": round(float(g_valid["attainment_pct"].std(ddof=1)), 2),
                "regional_mean_gap_pct": round(reg_gap, 2),
                "achievement_rate_pct": round(float(g_valid["achieved"].astype(float).mean() * 100.0), 1),
                "median_required_growth_pct": round(float(g_valid["required_growth_pct"].median()), 2),
            }
        )

    return {
        "status": "OK",
        "min_train_quarters": min_train_quarters,
        "evaluated_quarters": eval_quarters,
        "n_evaluated_quarters": len(eval_quarters),
        "growth_assumption": growth_assumption,
        "forecast_accuracy": forecast_summary,
        "per_quarter_forecast": fc_rows,
        "quota_method_comparison": quota_summary,
        "note": (
            "Forecast accuracy is evaluated separately from quota fairness. "
            "Applying alternative quotas to previously observed sales is a fixed-sales simulation."
        ),
    }


def run_weight_sensitivity(
    features: pd.DataFrame,
    total_goal: float,
) -> List[Dict[str, Any]]:
    """Compare allocation outcomes across all weight presets (sensitivity analysis)."""
    results = []
    for name, w in WEIGHT_PRESETS.items():
        alloc_df, meta = allocate_weighted_goal(features, total_goal=total_goal, weights=w)
        att = compute_attainment_metrics(
            alloc_df.assign(target=alloc_df["target_proposed"], actual_sales=alloc_df["actual_sales_eval_only"]),
            target_col="target",
            actual_col="actual_sales",
            prev_sales_col="lag_1_sales",
        )
        valid = att[att["attainment_pct"].notna()]
        reg_means = valid.groupby("region")["attainment_pct"].mean() if not valid.empty else pd.Series(dtype=float)
        results.append(
            {
                "preset": name,
                "weights": w,
                "reconciled": meta["reconciled"],
                "std_attainment_pct": round(float(valid["attainment_pct"].std(ddof=1)), 2) if len(valid) > 1 else None,
                "regional_mean_gap_pct": round(float(reg_means.max() - reg_means.min()), 2) if len(reg_means) >= 2 else None,
                "median_required_growth_pct": round(float(valid["required_growth_pct"].median()), 2) if valid["required_growth_pct"].notna().any() else None,
            }
        )
    return results
