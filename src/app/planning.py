"""Data for the interactive workspace. Keep all planning math in src.quota."""

import base64
from io import BytesIO
import json
import math
from pathlib import Path

import pandas as pd

from src.quota.allocation import (
    allocate_weighted_goal, compute_original_notebook_benchmark, derive_historical_goal,
)
from src.quota.backtest import run_rolling_backtest, run_weight_sensitivity
from src.quota.bayesian import fit_hierarchical_bayesian_forecast, summarize_predictive_draws
from src.quota.config import PROJECT1_SFE_V1_DIR, WEIGHT_PRESETS
from src.quota.data_loader import load_active_dataset, propose_period_mapping, validate_imported_period
from src.quota.fairness import add_review_flags, compute_attainment_metrics, run_fairness_diagnostics
from src.quota.features import build_point_in_time_features


def records(frame):
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def source_version(mode):
    if mode == "synthetic":
        return ()
    return tuple(path.stat().st_mtime_ns if path.exists() else None
                 for path in (PROJECT1_SFE_V1_DIR / name for name in
                              ("territories.csv", "territory_period.csv", "manifest.json")))


def load_panel(mode):
    if mode not in ("auto", "sfe_v1", "synthetic"):
        raise ValueError("Unknown source.")
    ds = load_active_dataset(mode)
    tp = ds.territory_period
    sales = tp.merge(ds.territories[["territory_id", "region"]], on="territory_id")
    history = sales.pivot_table(index="quarter_start", columns="region", values="sales",
                                aggfunc="sum", fill_value=0).sort_index()
    quarters = history.index.tolist()
    coverage = tp.groupby("quarter_start").agg(
        rows=("sales", "size"), territories=("territory_id", "nunique"),
        sales=("sales", "sum"), assigned=("assigned_target", "sum"),
    ).reset_index()
    return ds, {
        "mode": mode, "source": ds.source_mode, "manifest": ds.manifest,
        "quarters": quarters, "history": records(history.reset_index()),
        "coverage": records(coverage), "presets": WEIGHT_PRESETS,
        "missing": round(tp.assigned_target.isna().mean() * 100, 1),
        "backtest": run_rolling_backtest(ds.territories, tp, min_train_quarters=8),
    }


def build_plan(ds, quarter, weights, goal=None, fit=False, *, saved_forecast=None):
    t, tp = ds.territories, ds.territory_period
    features = build_point_in_time_features(t, tp, quarter)
    default = derive_historical_goal(features)
    goal = default if goal is None else round(float(goal), 2)
    if not math.isfinite(goal) or goal <= 0:
        raise ValueError("Choose a positive goal for a quarter with sales history.")
    bench = compute_original_notebook_benchmark(features, total_goal=goal)
    plan, meta = allocate_weighted_goal(bench, total_goal=goal, weights=weights)
    draws = {}
    if saved_forecast is not None:
        if fit or ds.source_mode != "standalone_synthetic":
            raise ValueError("Saved demo results are only for the synthetic panel.")
        draws, diagnostics = saved_forecast
        if diagnostics["cutoff_quarter"] != quarter or not draws:
            raise ValueError("The saved forecast does not match this quarter.")
    elif not fit and ds.source_mode == "standalone_synthetic" and quarter == "2024-10-01":
        # Use the reproducible demo fit on every host. Its key must match the
        # model inputs, quarter, model version, sampling settings and seed.
        draws, diagnostics = fit_hierarchical_bayesian_forecast(
            t, tp, quarter, mode="full", cache_only=True,
            cache_dir=Path(__file__).resolve().parent / "demo",
        )
        if draws:
            diagnostics["bundled_demo"] = True
    if not draws:
        draws, diagnostics = fit_hierarchical_bayesian_forecast(
            t, tp, quarter, mode="full", cache_only=not fit,
        )
    if draws:
        summaries = [summarize_predictive_draws(draws.get(row.territory_id, []), row.target_proposed)
                     for row in plan.itertuples()]
        plan = plan.join(pd.DataFrame(summaries, index=plan.index))
    plan["expected_sales"] = plan.get("forecast_median", plan.benchmark_forecast_raw)
    plan["target"] = plan.target_proposed
    plan["actual_sales"] = plan.actual_sales_eval_only
    plan = add_review_flags(compute_attainment_metrics(plan))
    return plan, {
        "quarter": quarter, "goal": goal, "defaultGoal": default, "weights": weights,
        "rows": records(plan), "allocation": meta, "diagnostics": diagnostics,
        "fairness": run_fairness_diagnostics(plan),
        "sensitivity": run_weight_sensitivity(features, goal),
    }


def validate_preview(request):
    content = BytesIO(base64.b64decode(request["file"], validate=True))
    if request["name"].lower().endswith(".xlsx"):
        frame = pd.read_excel(content, engine="openpyxl")
    else:
        frame = pd.read_csv(content)
    mapping = propose_period_mapping(frame)
    result = validate_imported_period(frame, {**mapping["exact_matches"], **mapping["alias_matches"]})
    return {"summary": result["summary"], "mapping": mapping,
            "rejected": records(result["rejected_df"]), "name": request["name"]}
