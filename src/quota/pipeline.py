"""One-command pipeline for Project 2 integrating with Project 1's sfe_v1 export.

Usage:
    python -m src.quota.pipeline
    python -m src.quota.pipeline --mode sfe_v1 --bayes-mode smoke
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from .allocation import allocate_weighted_goal, compute_original_notebook_benchmark, derive_historical_goal
from .backtest import run_rolling_backtest, run_weight_sensitivity
from .bayesian import fit_hierarchical_bayesian_forecast, summarize_predictive_draws
from .config import EXPORTS_DIR, PROJECT1_SFE_V1_DIR, REPORTS_DIR, QuotaConfig
from .data_loader import load_active_dataset, make_bias_control_fixtures
from .fairness import add_review_flags, compute_attainment_metrics, run_fairness_diagnostics
from .features import build_point_in_time_features


def run_pipeline(
    mode: str = "auto",
    sfe_v1_dir: Path = PROJECT1_SFE_V1_DIR,
    bayes_mode: str = "smoke",
    seed: int = 42,
    reports_dir: Path = REPORTS_DIR,
    exports_dir: Path = EXPORTS_DIR,
) -> Dict[str, Any]:
    cfg = QuotaConfig(seed=seed)
    reports_dir.mkdir(parents=True, exist_ok=True)
    exports_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load Project 1 sfe_v1 (or standalone synthetic fallback)
    ds = load_active_dataset(mode=mode, sfe_v1_dir=sfe_v1_dir, config=cfg)
    quarters = sorted(ds.territory_period["quarter_start"].unique().tolist())
    eval_q = quarters[-1]  # Holdout final quarter for evaluation

    # 2. Point-in-time features (zero future leakage)
    feats = build_point_in_time_features(ds.territories, ds.territory_period, cutoff_quarter=eval_q)
    goal = derive_historical_goal(feats, growth_assumption=cfg.default_goal_growth_assumption)

    # 3. Benchmark + Proposed 40/30/20/10 Allocation
    bench_df = compute_original_notebook_benchmark(feats, total_goal=goal)
    alloc_df, alloc_meta = allocate_weighted_goal(bench_df, total_goal=goal, weights=cfg.weights)

    # 4. Hierarchical Bayesian Forecast (PyMC + ArviZ)
    draws_by_t, bayes_diag = fit_hierarchical_bayesian_forecast(
        ds.territories,
        ds.territory_period,
        cutoff_quarter=eval_q,
        mode=bayes_mode,
        seed=seed,
    )
    if draws_by_t:
        b_rows = []
        for _, row in alloc_df.iterrows():
            tid = str(row["territory_id"])
            summ = summarize_predictive_draws(draws_by_t.get(tid, []), target=float(row["target_proposed"]))
            b_rows.append({"territory_id": tid, **summ})
        alloc_df = alloc_df.merge(pd.DataFrame(b_rows), on="territory_id", how="left")
        alloc_df["expected_sales"] = alloc_df["forecast_median"]
    else:
        alloc_df["forecast_mean"] = pd.NA
        alloc_df["forecast_median"] = pd.NA
        alloc_df["pi80_low"] = pd.NA
        alloc_df["pi80_high"] = pd.NA
        alloc_df["pi95_low"] = pd.NA
        alloc_df["pi95_high"] = pd.NA
        alloc_df["prob_achieve"] = pd.NA
        alloc_df["expected_sales"] = alloc_df["benchmark_forecast_raw"]

    alloc_df["target"] = alloc_df["target_proposed"]
    alloc_df["actual_sales"] = alloc_df["actual_sales_eval_only"]
    alloc_df = compute_attainment_metrics(
        alloc_df,
        target_col="target",
        actual_col="actual_sales",
        expected_col="expected_sales",
        prev_sales_col="lag_1_sales",
    )
    alloc_df = add_review_flags(
        alloc_df,
        prob_col="prob_achieve",
        low_thr=cfg.low_prob_review_threshold,
        high_thr=cfg.high_prob_review_threshold,
    )

    # 5. Fairness diagnostics & known-bias/neutral sanity checks
    fairness_res = run_fairness_diagnostics(
        alloc_df,
        group_col="region",
        target_col="target",
        actual_col="actual_sales",
        expected_col="expected_sales",
        prev_sales_col="lag_1_sales",
        low_prob_thr=cfg.low_prob_review_threshold,
        high_prob_thr=cfg.high_prob_review_threshold,
    )

    bias_df, neutral_df = make_bias_control_fixtures(seed=seed)
    bias_check = run_fairness_diagnostics(bias_df, group_col="region", target_col="target", actual_col="actual_sales")
    neutral_check = run_fairness_diagnostics(neutral_df, group_col="region", target_col="target", actual_col="actual_sales")

    # 6. Rolling-origin backtest & sensitivity analysis
    backtest_res = run_rolling_backtest(
        ds.territories,
        ds.territory_period,
        min_train_quarters=cfg.min_train_quarters,
        weights=cfg.weights,
        growth_assumption=cfg.default_goal_growth_assumption,
    )
    sensitivity = run_weight_sensitivity(feats, total_goal=goal)

    # 7. Save Tableau-compatible CSVs & reports
    alloc_df.to_csv(reports_dir / "territory_recommendations.csv", index=False)
    alloc_df.to_csv(exports_dir / "tableau_territory_quota_plan.csv", index=False)
    pd.DataFrame(fairness_res.get("group_summary", [])).to_csv(reports_dir / "fairness_region_summary.csv", index=False)
    pd.DataFrame(backtest_res.get("forecast_accuracy", [])).to_csv(reports_dir / "backtest_forecast_accuracy.csv", index=False)
    pd.DataFrame(backtest_res.get("quota_method_comparison", [])).to_csv(reports_dir / "backtest_quota_comparison.csv", index=False)

    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seed": seed,
        "source_mode": ds.source_mode,
        "manifest": ds.manifest,
        "eval_quarter": eval_q,
        "derived_total_goal": goal,
        "allocation_meta": alloc_meta,
        "bayesian_diagnostics": bayes_diag,
        "fairness_summary": {
            "overall_mean_attainment_pct": fairness_res.get("overall_mean_attainment_pct"),
            "overall_std_attainment_pct": fairness_res.get("overall_std_attainment_pct"),
            "overall_achievement_rate_pct": fairness_res.get("overall_achievement_rate_pct"),
            "max_regional_mean_gap_pct": fairness_res.get("max_regional_mean_gap_pct"),
            "anova": fairness_res.get("anova"),
            "kruskal_wallis": fairness_res.get("kruskal_wallis"),
            "review_flag_counts": fairness_res.get("review_flag_counts"),
            "group_summary": fairness_res.get("group_summary"),
            "correlations": fairness_res.get("correlations"),
            "regression": fairness_res.get("regression"),
        },
        "fixture_checks": {
            "known_bias_north_mean_attainment": next(
                (r["mean_attainment_pct"] for r in bias_check.get("group_summary", []) if r["region"] == "North"),
                None,
            ),
            "known_bias_max_gap": bias_check.get("max_regional_mean_gap_pct"),
            "neutral_max_gap": neutral_check.get("max_regional_mean_gap_pct"),
        },
        "backtest": backtest_res,
        "weight_sensitivity": sensitivity,
    }
    (reports_dir / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Project 2 quota, Bayesian & fairness pipeline.")
    parser.add_argument("--mode", choices=["auto", "sfe_v1", "synthetic"], default="auto")
    parser.add_argument("--bayes-mode", choices=["smoke", "full"], default="smoke")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    res = run_pipeline(mode=args.mode, bayes_mode=args.bayes_mode, seed=args.seed)
    print("Project 2 pipeline complete!")
    print(f"  Source mode:       {res['source_mode']}")
    print(f"  Eval quarter:      {res['eval_quarter']}")
    print(f"  Total goal:        ${res['derived_total_goal']:,.2f} (reconciled={res['allocation_meta']['reconciled']})")
    print(f"  Bayesian status:   {res['bayesian_diagnostics']['status']}")
    print(f"  Mean attainment:   {res['fairness_summary']['overall_mean_attainment_pct']}%")
    print(f"  Max regional gap:  {res['fairness_summary']['max_regional_mean_gap_pct']} pp")


if __name__ == "__main__":
    main()
