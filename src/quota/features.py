"""Strictly point-in-time feature engineering (zero future leakage!).

Every feature for a target quarter `cutoff_quarter` uses ONLY realized sales with
`quarter_start < cutoff_quarter` (because realized sales become available only after quarter close)
and planning inputs known on or before `cutoff_quarter`'s `as_of_date`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def build_point_in_time_features(
    territories: pd.DataFrame,
    territory_period: pd.DataFrame,
    cutoff_quarter: str,
) -> pd.DataFrame:
    """Build planning features for `cutoff_quarter` strictly without looking at future actuals."""
    cut_ts = pd.Timestamp(cutoff_quarter)
    tp = territory_period.copy()
    tp["_q_dt"] = pd.to_datetime(tp["quarter_start"])
    tp = tp.sort_values(["territory_id", "_q_dt"])

    # Strictly historical realized sales BEFORE cutoff_quarter
    hist = tp[tp["_q_dt"] < cut_ts].copy()

    # Planning inputs at cutoff_quarter (if present), else carry forward latest known
    curr_rows = tp[tp["_q_dt"] == cut_ts].copy()
    curr_map = curr_rows.set_index("territory_id").to_dict("index") if not curr_rows.empty else {}

    t_df = territories.copy().sort_values("territory_id").reset_index(drop=True)
    out_rows = []
    for _, t_row in t_df.iterrows():
        tid = str(t_row["territory_id"])
        reg = str(t_row["region"])
        h = hist[hist["territory_id"] == tid].sort_values("_q_dt")
        s_vals = pd.to_numeric(h["sales"], errors="coerce").dropna().to_numpy(dtype=float)

        n_hist = len(s_vals)
        lag_1 = float(s_vals[-1]) if n_hist >= 1 else np.nan
        lag_4 = float(s_vals[-4]) if n_hist >= 4 else np.nan
        trailing_4q_avg = float(np.mean(s_vals[-4:])) if n_hist >= 1 else np.nan
        trailing_4q_sum = float(np.sum(s_vals[-4:])) if n_hist >= 1 else np.nan
        trailing_8q_avg = float(np.mean(s_vals[-8:])) if n_hist >= 1 else np.nan
        seasonal_naive = lag_4 if n_hist >= 4 else lag_1

        if np.isfinite(lag_1) and np.isfinite(lag_4) and lag_4 > 0:
            yoy_growth_pct = (lag_1 - lag_4) / lag_4 * 100.0
        elif n_hist >= 2 and s_vals[-2] > 0:
            yoy_growth_pct = (s_vals[-1] - s_vals[-2]) / s_vals[-2] * 100.0
        else:
            yoy_growth_pct = 0.0

        # Planning attributes (same-period currency check)
        c_info = curr_map.get(tid)
        if c_info is not None:
            mkt_pot = float(c_info["market_potential"]) if pd.notna(c_info.get("market_potential")) else np.nan
            cap_hrs = float(c_info["capacity_hours"]) if pd.notna(c_info.get("capacity_hours")) else 0.0
            wl_hrs = float(c_info["planned_workload_hours"]) if pd.notna(c_info.get("planned_workload_hours")) else 0.0
            comp_idx = float(c_info["competition_index"]) if pd.notna(c_info.get("competition_index")) else 0.5
            as_of_dt = str(c_info.get("as_of_date", (cut_ts - pd.Timedelta(days=1)).strftime("%Y-%m-%d")))
            actual_sales = float(c_info["sales"]) if pd.notna(c_info.get("sales")) else np.nan
            recorded_target = float(c_info["assigned_target"]) if pd.notna(c_info.get("assigned_target")) else np.nan
        else:
            last_h = h.iloc[-1] if not h.empty else {}
            mkt_pot = float(last_h.get("market_potential", np.nan)) if len(h) else np.nan
            cap_hrs = float(last_h.get("capacity_hours", 0.0)) if len(h) else 0.0
            wl_hrs = float(last_h.get("planned_workload_hours", 0.0)) if len(h) else 0.0
            comp_idx = float(last_h.get("competition_index", 0.5)) if len(h) else 0.5
            as_of_dt = (cut_ts - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            actual_sales = np.nan
            recorded_target = np.nan

        # Positive reachable opportunity gap (comparable quarterly currency: market_potential vs trailing_4q_avg)
        if np.isfinite(mkt_pot) and np.isfinite(trailing_4q_avg):
            opp_gap = max(0.0, mkt_pot - trailing_4q_avg)
        elif np.isfinite(mkt_pot):
            opp_gap = max(0.0, mkt_pot)
        else:
            opp_gap = 0.0

        is_new_territory = n_hist == 0
        is_zero_capacity = cap_hrs <= 0.0
        is_intermittent = bool(n_hist >= 2 and np.any(s_vals == 0))

        out_rows.append(
            {
                "territory_id": tid,
                "region": reg,
                "quarter_start": cut_ts.strftime("%Y-%m-%d"),
                "as_of_date": as_of_dt,
                "n_hist_quarters": int(n_hist),
                "lag_1_sales": round(lag_1, 2) if np.isfinite(lag_1) else np.nan,
                "lag_4_sales": round(lag_4, 2) if np.isfinite(lag_4) else np.nan,
                "trailing_4q_avg": round(trailing_4q_avg, 2) if np.isfinite(trailing_4q_avg) else np.nan,
                "trailing_4q_sum": round(trailing_4q_sum, 2) if np.isfinite(trailing_4q_sum) else np.nan,
                "trailing_8q_avg": round(trailing_8q_avg, 2) if np.isfinite(trailing_8q_avg) else np.nan,
                "seasonal_naive_forecast": round(seasonal_naive, 2) if np.isfinite(seasonal_naive) else np.nan,
                "yoy_growth_pct": round(float(yoy_growth_pct), 2),
                "market_potential": round(mkt_pot, 2) if np.isfinite(mkt_pot) else np.nan,
                "opportunity_gap": round(opp_gap, 2),
                "capacity_hours": round(cap_hrs, 2),
                "planned_workload_hours": round(wl_hrs, 2),
                "competition_index": round(comp_idx, 3),
                "is_new_territory": is_new_territory,
                "is_zero_capacity": is_zero_capacity,
                "is_intermittent_sales": is_intermittent,
                "recorded_target": recorded_target,
                # Holdout actual kept ONLY for post-hoc evaluation; never used in allocation/forecasting
                "actual_sales_eval_only": actual_sales,
            }
        )

    return pd.DataFrame(out_rows)
