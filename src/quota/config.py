"""Central configuration for Project 2 quota allocation, Bayesian forecasting, and fairness testing."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict


REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT1_SFE_V1_DIR = REPO_ROOT.parent / "Pharma-SFE-Territory-Optimization" / "exports" / "sfe_v1"
GENERATED_DATA_DIR = REPO_ROOT / "Data" / "generated"
CACHE_DIR = REPO_ROOT / ".cache"
EXPORTS_DIR = REPO_ROOT / "exports"
REPORTS_DIR = REPO_ROOT / "reports"
DOCS_DIR = REPO_ROOT / "docs"

# Proposed starting weights (hypotheses only, NEVER company policy)
DEFAULT_ALLOCATION_WEIGHTS: Dict[str, float] = {
    "historical_sales": 0.40,
    "market_potential": 0.30,
    "growth_opportunity": 0.20,
    "capacity": 0.10,
}

# Sensitivity preset profiles
WEIGHT_PRESETS: Dict[str, Dict[str, float]] = {
    "proposed_default": dict(DEFAULT_ALLOCATION_WEIGHTS),
    "no_growth_gap": {
        "historical_sales": 0.50,
        "market_potential": 0.375,
        "growth_opportunity": 0.0,
        "capacity": 0.125,
    },
    "historical_heavy": {
        "historical_sales": 0.70,
        "market_potential": 0.15,
        "growth_opportunity": 0.10,
        "capacity": 0.05,
    },
    "equal_weight": {
        "historical_sales": 0.25,
        "market_potential": 0.25,
        "growth_opportunity": 0.25,
        "capacity": 0.25,
    },
    "potential_heavy": {
        "historical_sales": 0.20,
        "market_potential": 0.50,
        "growth_opportunity": 0.20,
        "capacity": 0.10,
    },
}


@dataclass
class QuotaConfig:
    seed: int = 42
    currency: str = "USD"
    n_territories: int = 50
    n_quarters: int = 16
    start_quarter: str = "2021-01-01"
    min_train_quarters: int = 8

    # Original notebook benchmark parameters
    benchmark_w_recent: float = 0.60
    benchmark_w_avg: float = 0.40
    benchmark_cap_limit: float = 0.35

    # Default allocation weights
    weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_ALLOCATION_WEIGHTS))

    # Review flags (flag for review only — not proof of unfairness)
    low_prob_review_threshold: float = 0.25
    high_prob_review_threshold: float = 0.85

    # Derived historical goal growth assumption when no recorded goal exists
    default_goal_growth_assumption: float = 0.05
