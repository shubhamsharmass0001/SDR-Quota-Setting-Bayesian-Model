"""Deterministic question-routing assistant (zero hallucinated numbers, no vector DB for math).

Supports the 5 required questions and safely rejects unsupported queries:
1. "Which territories have the hardest targets?"
2. "Which regions repeatedly miss targets?"
3. "How is previous sales volume associated with attainment?"
4. "What changes if market potential gets 40% weight?"
5. "Which targets warrant review?"
"""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from .allocation import allocate_weighted_goal
from .fairness import compute_attainment_metrics, run_fairness_diagnostics


def answer_planning_question(
    question: str,
    alloc_df: pd.DataFrame,
    total_goal: float,
    period_label: str = "2024-10-01",
    method_label: str = "proposed_40_30_20_10",
) -> Dict[str, Any]:
    """Route a manager question to deterministic analytics functions and cite evidence."""
    q = question.strip().lower()
    if not q:
        return {"supported": False, "answer": "Please enter a supported planning question.", "evidence": []}

    work = alloc_df.copy()
    if "target" not in work.columns and "target_proposed" in work.columns:
        work["target"] = work["target_proposed"]
    if "actual_sales" not in work.columns and "actual_sales_eval_only" in work.columns:
        work["actual_sales"] = work["actual_sales_eval_only"]
    if "expected_sales" not in work.columns:
        work["expected_sales"] = work.get("forecast_median", work.get("benchmark_forecast_raw"))

    work = compute_attainment_metrics(work, target_col="target", actual_col="actual_sales", expected_col="expected_sales", prev_sales_col="lag_1_sales")

    # 1. Hardest targets
    if "hardest" in q or "highest difficulty" in q or "toughest" in q:
        col = "target_difficulty" if work["target_difficulty"].notna().any() else "required_growth_pct"
        top = work.dropna(subset=[col]).sort_values(col, ascending=False).head(5)
        items = [
            {
                "territory_id": r["territory_id"],
                "region": r["region"],
                col: round(float(r[col]), 4),
                "target": round(float(r["target"]), 2),
            }
            for _, r in top.iterrows()
        ]
        return {
            "supported": True,
            "intent": "hardest_targets",
            "period": period_label,
            "method": method_label,
            "answer": f"Top 5 territories with the highest `{col}` for `{period_label}` (`{method_label}`).",
            "evidence": items,
        }

    # 2. Regions repeatedly missing targets
    if "region" in q and ("miss" in q or "below" in q or "underperform" in q):
        valid = work[work["achieved"].notna()]
        if valid.empty:
            return {"supported": True, "intent": "regional_misses", "answer": "No actual sales available yet to measure misses.", "evidence": []}
        reg = (
            valid.groupby("region", as_index=False)
            .agg(
                n=("territory_id", "count"),
                miss_rate_pct=("achieved", lambda s: round(float((1.0 - s.astype(float).mean()) * 100.0), 1)),
                mean_attainment_pct=("attainment_pct", lambda s: round(float(s.mean()), 2)),
            )
            .sort_values("miss_rate_pct", ascending=False)
        )
        return {
            "supported": True,
            "intent": "regional_misses",
            "period": period_label,
            "method": method_label,
            "answer": f"Regions ranked by quota miss rate (`actual < target`) for `{period_label}` (`{method_label}`).",
            "evidence": reg.to_dict(orient="records"),
        }

    # 3. Previous sales volume vs attainment
    if "previous sales" in q or "lag" in q or "sales volume" in q or "associated" in q:
        diag = run_fairness_diagnostics(work, group_col="region", target_col="target", actual_col="actual_sales")
        hit = next((c for c in diag.get("correlations", []) if c["feature"] == "lag_1_sales"), None)
        if hit is None:
            return {"supported": True, "intent": "sales_attainment_corr", "answer": "Insufficient data to compute correlation.", "evidence": []}
        return {
            "supported": True,
            "intent": "sales_attainment_corr",
            "period": period_label,
            "method": method_label,
            "answer": (
                f"Across `n={hit['n']}` territories (`{period_label}`): Pearson `r={hit['pearson_r']}` (p={hit['pearson_p']}), "
                f"Spearman `rho={hit['spearman_rho']}` (p={hit['spearman_p']}) between `lag_1_sales` and `attainment_pct`. "
                "Exploratory association only — does not establish causality."
            ),
            "evidence": [hit],
        }

    # 4. What changes if market potential gets 40% weight?
    if "40%" in q or ("potential" in q and "weight" in q):
        alt_w = {
            "historical_sales": 0.35,
            "market_potential": 0.40,
            "growth_opportunity": 0.15,
            "capacity": 0.10,
        }
        alt_df, meta = allocate_weighted_goal(work, total_goal=total_goal, weights=alt_w)
        comp = work[["territory_id", "region", "target"]].merge(
            alt_df[["territory_id", "target_proposed"]].rename(columns={"target_proposed": "target_alt"}),
            on="territory_id",
        )
        comp["delta"] = (comp["target_alt"] - comp["target"]).round(2)
        top_chg = comp.reindex(comp["delta"].abs().sort_values(ascending=False).index).head(5)
        return {
            "supported": True,
            "intent": "what_if_potential_40",
            "period": period_label,
            "method": "what_if_35_40_15_10",
            "answer": (
                "Reweighting to `35% historical_sales / 40% market_potential / 15% growth_opportunity / 10% capacity` "
                f"(reconciled total: `${meta['post_round_total']:,.2f}`). Showing top 5 largest absolute target shifts."
            ),
            "evidence": top_chg.to_dict(orient="records"),
        }

    # 5. Targets warranting review
    if "review" in q or "flag" in q or "exception" in q:
        flagged = work[work.get("review_flag", pd.Series("NORMAL", index=work.index)).isin(["REVIEW_LOW_PROB", "REVIEW_HIGH_PROB"])]
        if flagged.empty:
            return {
                "supported": True,
                "intent": "review_flags",
                "period": period_label,
                "method": method_label,
                "answer": f"No territories currently exceed review bands (<25% or >85% success probability) for `{period_label}`.",
                "evidence": [],
            }
        cols = [c for c in ["territory_id", "region", "target", "prob_achieve", "review_flag"] if c in flagged.columns]
        return {
            "supported": True,
            "intent": "review_flags",
            "period": period_label,
            "method": method_label,
            "answer": f"Found **{len(flagged)}** territory targets flagged for managerial review (`{period_label}`).",
            "evidence": flagged[cols].head(10).to_dict(orient="records"),
        }

    return {
        "supported": False,
        "intent": "unsupported",
        "answer": (
            "Unsupported question. Supported topics: hardest targets, regions repeatedly missing targets, "
            "previous sales vs attainment correlation, market potential 40% weight what-if, and targets warranting review."
        ),
        "evidence": [],
    }
