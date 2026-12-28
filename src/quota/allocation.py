"""Target allocation engine: benchmark, proportional, and 4-factor weighted share allocator.

Key guarantees:
- Proposed default weights: 40% historical_sales, 30% market_potential, 20% growth_opportunity, 10% capacity.
- Rejects invalid weights (negative or sum != 1.0 within tolerance).
- Handles all-zero factors via explicit weight redistribution (recorded in output).
- Allocates rounding residuals deterministically so totals reconcile EXACTLY to `total_goal`.
- Supports growth guardrails (lower/upper bounds) & managerial overrides with infeasibility detection.
- Reproduces original notebook benchmark: 0.60 * recent_q + 0.40 * avg_8q capped at ±35% of recent actuals.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import DEFAULT_ALLOCATION_WEIGHTS


FACTOR_KEYS = ["historical_sales", "market_potential", "growth_opportunity", "capacity"]


def validate_and_normalize_weights(weights: Dict[str, float]) -> Dict[str, float]:
    """Validate factor weights: all required keys present, nonnegative, sum == 1.0."""
    for k in FACTOR_KEYS:
        if k not in weights:
            raise ValueError(f"Missing required weight key '{k}'")
        if float(weights[k]) < 0.0:
            raise ValueError(f"Weight '{k}' must be nonnegative, got {weights[k]}")
    total = sum(float(weights[k]) for k in FACTOR_KEYS)
    if total <= 0.0 or not math.isclose(total, 1.0, rel_tol=1e-4, abs_tol=1e-4):
        raise ValueError(f"Weights must sum to 1.0 (got {total:.6f})")
    return {k: float(weights[k]) / total for k in FACTOR_KEYS}


def _round_reconcile(values: np.ndarray, total_goal: float, decimals: int = 2) -> np.ndarray:
    """Round targets deterministically and allocate residual to largest fractional remainder."""
    scale = 10 ** decimals
    target_int = int(round(total_goal * scale))
    raw_scaled = values * scale
    floored = np.floor(raw_scaled)
    residual = int(target_int - int(floored.sum()))
    frac = raw_scaled - floored
    order = np.argsort(-frac, kind="mergesort")
    if residual > 0:
        for i in range(residual):
            floored[order[i % len(order)]] += 1
    elif residual < 0:
        rev_order = np.argsort(frac, kind="mergesort")
        for i in range(abs(residual)):
            idx = rev_order[i % len(rev_order)]
            if floored[idx] >= 1:
                floored[idx] -= 1
    return np.round(floored / scale, decimals)


def compute_original_notebook_benchmark(
    features: pd.DataFrame,
    total_goal: Optional[float] = None,
    w_recent: float = 0.60,
    w_avg: float = 0.40,
    cap_limit: float = 0.35,
) -> pd.DataFrame:
    """Reproduce original notebook territory forecast: 0.60*recent + 0.40*last_8_avg capped at ±35% of recent."""
    df = features.copy()
    recent = pd.to_numeric(df["lag_1_sales"], errors="coerce").fillna(0.0)
    avg8 = pd.to_numeric(df["trailing_8q_avg"], errors="coerce").fillna(recent)
    raw_fc = w_recent * recent + w_avg * avg8

    # Cap relative to recent actuals (matches original notebook cell 24)
    lower = recent * (1.0 - cap_limit)
    upper = recent * (1.0 + cap_limit)
    capped = np.where(recent > 0, np.clip(raw_fc, lower, upper), raw_fc)

    df["benchmark_forecast_raw"] = np.round(capped, 2)
    raw_sum = float(np.sum(capped))
    if total_goal is not None and raw_sum > 0:
        scaled = capped * (total_goal / raw_sum)
        df["benchmark_target_rescaled"] = _round_reconcile(scaled, total_goal)
    else:
        df["benchmark_target_rescaled"] = df["benchmark_forecast_raw"]
    return df


def allocate_weighted_goal(
    df: pd.DataFrame,
    total_goal: float,
    weights: Optional[Dict[str, float]] = None,
    overrides: Optional[Dict[str, float]] = None,
    min_growth_pct: Optional[float] = None,
    max_growth_pct: Optional[float] = None,
    exclude_territories: Optional[List[str]] = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Allocate a fixed total_goal across eligible territories using factor shares.

    Expects either raw factor columns (`trailing_4q_avg`/`historical_sales`, `market_potential`,
    `opportunity_gap`/`growth_opportunity`, `capacity_hours`/`capacity`) OR pre-computed
    `share_<factor>` columns (for exact fixture tests).
    """
    if total_goal <= 0:
        raise ValueError(f"total_goal must be positive, got {total_goal}")

    w = validate_and_normalize_weights(weights or DEFAULT_ALLOCATION_WEIGHTS)
    out = df.copy().reset_index(drop=True)
    excl = set(exclude_territories or [])
    out["is_eligible"] = ~out["territory_id"].astype(str).isin(excl)
    out["exclusion_reason"] = np.where(out["is_eligible"], "", "CLOSED_OR_EXCLUDED")

    elig_idx = out.index[out["is_eligible"]].tolist()
    if not elig_idx:
        raise ValueError("No eligible territories available for allocation.")

    # Resolve factor values or explicit share_* columns
    col_candidates = {
        "historical_sales": ["share_historical_sales", "historical_sales", "trailing_4q_avg", "lag_1_sales"],
        "market_potential": ["share_market_potential", "market_potential"],
        "growth_opportunity": ["share_growth_opportunity", "growth_opportunity", "opportunity_gap"],
        "capacity": ["share_capacity", "capacity", "capacity_hours"],
    }

    factor_shares: Dict[str, np.ndarray] = {}
    redistributed_weights = dict(w)
    zero_factors: List[str] = []

    for fk in FACTOR_KEYS:
        chosen_col = next((c for c in col_candidates[fk] if c in out.columns), None)
        if chosen_col is None:
            vals = np.zeros(len(elig_idx), dtype=float)
        else:
            vals = pd.to_numeric(out.loc[elig_idx, chosen_col], errors="coerce").fillna(0.0).to_numpy(dtype=float)
            vals = np.maximum(0.0, vals)
        s = float(vals.sum())
        if s <= 0.0:
            zero_factors.append(fk)
            factor_shares[fk] = np.zeros(len(elig_idx), dtype=float)
        else:
            factor_shares[fk] = vals / s

    # Redistribute weight from all-zero factors across remaining positive factors
    if zero_factors:
        rem_keys = [k for k in FACTOR_KEYS if k not in zero_factors and redistributed_weights[k] > 0]
        if not rem_keys:
            # Equal share fallback across eligible territories
            redistributed_weights = {k: 0.0 for k in FACTOR_KEYS}
            combined_share = np.full(len(elig_idx), 1.0 / len(elig_idx))
        else:
            rem_sum = sum(redistributed_weights[k] for k in rem_keys)
            redistributed_weights = {
                k: (redistributed_weights[k] / rem_sum if k in rem_keys else 0.0) for k in FACTOR_KEYS
            }
            combined_share = sum(redistributed_weights[k] * factor_shares[k] for k in FACTOR_KEYS)
    else:
        combined_share = sum(redistributed_weights[k] * factor_shares[k] for k in FACTOR_KEYS)

    # Normalize combined share defensively
    c_sum = float(combined_share.sum())
    combined_share = combined_share / c_sum if c_sum > 0 else np.full(len(elig_idx), 1.0 / len(elig_idx))
    raw_targets = combined_share * total_goal

    # Apply managerial overrides & optional growth guardrails
    override_map = {str(k): float(v) for k, v in (overrides or {}).items()}
    locked_mask = np.zeros(len(elig_idx), dtype=bool)
    adjusted = raw_targets.copy()
    override_sum = 0.0
    for pos, idx in enumerate(elig_idx):
        tid = str(out.loc[idx, "territory_id"])
        if tid in override_map:
            if override_map[tid] < 0:
                raise ValueError(f"Negative override for {tid}")
            adjusted[pos] = override_map[tid]
            locked_mask[pos] = True
            override_sum += override_map[tid]

    if override_sum > total_goal + 1e-6:
        raise ValueError(
            f"Managerial overrides sum ({override_sum:,.2f}) exceed total_goal ({total_goal:,.2f})"
        )

    remaining_goal = total_goal - override_sum
    free_mask = ~locked_mask
    if free_mask.any():
        free_base = raw_targets[free_mask]
        fb_sum = float(free_base.sum())
        free_alloc = (free_base / fb_sum * remaining_goal) if fb_sum > 0 else np.full(int(free_mask.sum()), remaining_goal / int(free_mask.sum()))

        # Optional growth guardrails relative to lag_1_sales
        if (min_growth_pct is not None or max_growth_pct is not None) and "lag_1_sales" in out.columns:
            free_indices = [elig_idx[p] for p in np.where(free_mask)[0]]
            lag_vals = pd.to_numeric(out.loc[free_indices, "lag_1_sales"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
            lo = np.where(lag_vals > 0, lag_vals * (1.0 + (min_growth_pct or -100.0) / 100.0), 0.0)
            hi = np.where(lag_vals > 0, lag_vals * (1.0 + (max_growth_pct if max_growth_pct is not None else 1e6) / 100.0), remaining_goal)
            lo = np.maximum(0.0, lo)
            hi = np.maximum(lo, hi)

            if lo.sum() > remaining_goal + 1e-2 or hi.sum() < remaining_goal - 1e-2:
                raise ValueError(
                    f"Infeasible growth guardrails: feasible sum range [{lo.sum():,.2f}, {hi.sum():,.2f}] "
                    f"does not cover remaining goal {remaining_goal:,.2f}"
                )

            # Iterative water-filling projection onto box + sum constraint
            cur = free_alloc.copy()
            for _ in range(30):
                cur = np.clip(cur, lo, hi)
                diff = remaining_goal - float(cur.sum())
                if abs(diff) < 1e-4:
                    break
                if diff > 0:
                    room = hi - cur
                else:
                    room = cur - lo
                open_m = room > 1e-6
                if not open_m.any():
                    break
                cur[open_m] += diff * (room[open_m] / float(room[open_m].sum()))
            free_alloc = cur

        adjusted[free_mask] = free_alloc

    pre_round_total = float(adjusted.sum())
    rounded = _round_reconcile(adjusted, total_goal, decimals=2)

    out["target_pre_round"] = 0.0
    out["target_proposed"] = 0.0
    out["combined_share"] = 0.0
    out["override_applied"] = False
    for fk in FACTOR_KEYS:
        out[f"share_{fk}"] = 0.0

    for pos, idx in enumerate(elig_idx):
        out.loc[idx, "target_pre_round"] = round(float(adjusted[pos]), 4)
        out.loc[idx, "target_proposed"] = float(rounded[pos])
        out.loc[idx, "combined_share"] = round(float(combined_share[pos]), 6)
        out.loc[idx, "override_applied"] = bool(locked_mask[pos])
        for fk in FACTOR_KEYS:
            out.loc[idx, f"share_{fk}"] = round(float(factor_shares[fk][pos]), 6)

    post_round_total = float(out["target_proposed"].sum())
    meta = {
        "total_goal": round(total_goal, 2),
        "pre_round_total": round(pre_round_total, 4),
        "post_round_total": round(post_round_total, 2),
        "rounding_residual": round(post_round_total - total_goal, 4),
        "reconciled": abs(post_round_total - total_goal) < 0.01,
        "requested_weights": w,
        "effective_weights": redistributed_weights,
        "zero_factors_redistributed": zero_factors,
        "eligible_territories": int(len(elig_idx)),
        "excluded_territories": int(len(excl)),
        "override_count": int(len(override_map)),
    }
    return out, meta


def derive_historical_goal(features: pd.DataFrame, growth_assumption: float = 0.05) -> float:
    """Derive planning goal strictly from prior trailing sales + declared growth assumption (no future leakage)."""
    base = float(pd.to_numeric(features["lag_1_sales"], errors="coerce").fillna(0.0).sum())
    if base <= 0:
        base = float(pd.to_numeric(features["trailing_4q_avg"], errors="coerce").fillna(0.0).sum())
    return round(base * (1.0 + growth_assumption), 2)
