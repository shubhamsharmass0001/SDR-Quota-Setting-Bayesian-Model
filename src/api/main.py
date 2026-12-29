"""Typed FastAPI service for Project 2: Quota Setting, Bayesian Forecasting & Fairness Testing.

Endpoints:
- GET  /health
- POST /forecast
- POST /allocate
- POST /fairness
- POST /backtest
- POST /insights
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.quota.allocation import allocate_weighted_goal, compute_original_notebook_benchmark, derive_historical_goal
from src.quota.assistant import answer_planning_question
from src.quota.backtest import run_rolling_backtest
from src.quota.bayesian import fit_hierarchical_bayesian_forecast, summarize_predictive_draws
from src.quota.config import DEFAULT_ALLOCATION_WEIGHTS, QuotaConfig
from src.quota.data_loader import LoadedDataset, load_active_dataset
from src.quota.fairness import add_review_flags, compute_attainment_metrics, run_fairness_diagnostics
from src.quota.features import build_point_in_time_features


class State:
    def __init__(self) -> None:
        self.config = QuotaConfig()
        self.dataset: Optional[LoadedDataset] = None

    def get_dataset(self) -> LoadedDataset:
        if self.dataset is None:
            self.dataset = load_active_dataset(mode="auto", config=self.config)
        return self.dataset


state = State()

app = FastAPI(
    title="Sales Target Setting, Bayesian Forecasting & Fairness API",
    version="1.0.0",
    description="Portfolio simulation API integrating Project 1 sfe_v1 data (pseudonymous IDs only).",
)


class ForecastRequest(BaseModel):
    cutoff_quarter: str = Field("2024-10-01", examples=["2024-10-01"])
    mode: str = Field("full", examples=["full", "smoke"])
    seed: int = 42


class AllocateRequest(BaseModel):
    cutoff_quarter: str = Field("2024-10-01", examples=["2024-10-01"])
    total_goal: Optional[float] = Field(None, gt=0)
    weights: Dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_ALLOCATION_WEIGHTS))
    overrides: Dict[str, float] = Field(default_factory=dict)
    min_growth_pct: Optional[float] = None
    max_growth_pct: Optional[float] = None
    exclude_territories: List[str] = Field(default_factory=list)


class FairnessRequest(BaseModel):
    cutoff_quarter: str = Field("2024-10-01", examples=["2024-10-01"])
    total_goal: Optional[float] = Field(None, gt=0)
    weights: Dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_ALLOCATION_WEIGHTS))
    group_col: str = Field("region", examples=["region"])


class BacktestRequest(BaseModel):
    min_train_quarters: int = Field(8, ge=4, le=14)
    weights: Dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_ALLOCATION_WEIGHTS))
    growth_assumption: float = Field(0.05, ge=-0.5, le=1.0)


class InsightsRequest(BaseModel):
    question: str = Field(..., examples=["Which territories have the hardest targets?"])
    cutoff_quarter: str = Field("2024-10-01", examples=["2024-10-01"])
    total_goal: Optional[float] = None


@app.get("/health")
def health() -> Dict[str, Any]:
    ds = state.get_dataset()
    return {
        "status": "ok",
        "service": "quota-fairness-api",
        "source_mode": ds.source_mode,
        "territories": int(len(ds.territories)),
        "period_rows": int(len(ds.territory_period)),
        "is_synthetic": True,
    }


@app.post("/forecast")
def forecast(req: ForecastRequest) -> Dict[str, Any]:
    ds = state.get_dataset()
    if req.mode not in ("smoke", "full"):
        raise HTTPException(status_code=400, detail="mode must be 'smoke' or 'full'")
    draws, diag = fit_hierarchical_bayesian_forecast(
        ds.territories, ds.territory_period, cutoff_quarter=req.cutoff_quarter, mode=req.mode, seed=req.seed
    )
    feats = build_point_in_time_features(ds.territories, ds.territory_period, req.cutoff_quarter)
    bench = compute_original_notebook_benchmark(feats)
    rows = []
    for _, r in bench.iterrows():
        tid = str(r["territory_id"])
        summ = summarize_predictive_draws(draws.get(tid, []), target=None) if draws else {}
        rows.append(
            {
                "territory_id": tid,
                "region": r["region"],
                "benchmark_forecast_raw": float(r["benchmark_forecast_raw"]),
                **summ,
            }
        )
    return {"cutoff_quarter": req.cutoff_quarter, "diagnostics": diag, "forecasts": rows}


@app.post("/allocate")
def allocate(req: AllocateRequest) -> Dict[str, Any]:
    ds = state.get_dataset()
    feats = build_point_in_time_features(ds.territories, ds.territory_period, req.cutoff_quarter)
    goal = req.total_goal if req.total_goal is not None else derive_historical_goal(feats)
    bench = compute_original_notebook_benchmark(feats, total_goal=goal)
    try:
        alloc_df, meta = allocate_weighted_goal(
            bench,
            total_goal=goal,
            weights=req.weights,
            overrides=req.overrides,
            min_growth_pct=req.min_growth_pct,
            max_growth_pct=req.max_growth_pct,
            exclude_territories=req.exclude_territories,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    records = alloc_df[
        ["territory_id", "region", "lag_1_sales", "benchmark_target_rescaled", "target_pre_round", "target_proposed", "combined_share", "override_applied"]
    ].where(pd.notna(alloc_df), None).to_dict(orient="records")
    return {"cutoff_quarter": req.cutoff_quarter, "meta": meta, "allocations": records}


@app.post("/fairness")
def fairness(req: FairnessRequest) -> Dict[str, Any]:
    ds = state.get_dataset()
    feats = build_point_in_time_features(ds.territories, ds.territory_period, req.cutoff_quarter)
    goal = req.total_goal if req.total_goal is not None else derive_historical_goal(feats)
    bench = compute_original_notebook_benchmark(feats, total_goal=goal)
    try:
        alloc_df, meta = allocate_weighted_goal(bench, total_goal=goal, weights=req.weights)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    alloc_df["target"] = alloc_df["target_proposed"]
    alloc_df["actual_sales"] = alloc_df["actual_sales_eval_only"]
    alloc_df["expected_sales"] = alloc_df["benchmark_forecast_raw"]
    res = run_fairness_diagnostics(alloc_df, group_col=req.group_col)
    return {"cutoff_quarter": req.cutoff_quarter, "allocation_meta": meta, "fairness": res}


@app.post("/backtest")
def backtest(req: BacktestRequest) -> Dict[str, Any]:
    ds = state.get_dataset()
    res = run_rolling_backtest(
        ds.territories,
        ds.territory_period,
        min_train_quarters=req.min_train_quarters,
        weights=req.weights,
        growth_assumption=req.growth_assumption,
    )
    return res


@app.post("/insights")
def insights(req: InsightsRequest) -> Dict[str, Any]:
    ds = state.get_dataset()
    feats = build_point_in_time_features(ds.territories, ds.territory_period, req.cutoff_quarter)
    goal = req.total_goal if req.total_goal is not None else derive_historical_goal(feats)
    bench = compute_original_notebook_benchmark(feats, total_goal=goal)
    alloc_df, _ = allocate_weighted_goal(bench, total_goal=goal, weights=state.config.weights)
    alloc_df["expected_sales"] = alloc_df["benchmark_forecast_raw"]
    return answer_planning_question(req.question, alloc_df, total_goal=goal, period_label=req.cutoff_quarter)
