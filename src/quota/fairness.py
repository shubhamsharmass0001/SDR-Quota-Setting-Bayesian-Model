"""Target fairness testing, statistical diagnostics, and review flags.

Key definitions:
- attainment_pct = 100 * actual_sales / target (undefined denominators -> NaN + reason_code)
- target_difficulty = target / expected_sales
- required_growth_pct = 100 * (target - previous_sales) / previous_sales
- achieved = actual_sales >= target (for valid positive targets)

Statistical tests:
- Pearson & Spearman correlations (exploratory)
- Group summaries with territory-weighted & sales-weighted means + Welch ANOVA / Kruskal-Wallis
- OLS regression (statsmodels) of attainment on lagged sales, lagged growth, region,
  market_potential, competition_index, capacity_hours with quarter effects & territory-clustered SEs
  (no territory FE alongside time-invariant region!)
- Benjamini-Hochberg FDR multiple-testing correction on pairwise/predictor p-values
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests


def compute_attainment_metrics(
    df: pd.DataFrame,
    target_col: str = "target",
    actual_col: str = "actual_sales",
    expected_col: Optional[str] = "expected_sales",
    prev_sales_col: Optional[str] = "lag_1_sales",
) -> pd.DataFrame:
    """Compute attainment, difficulty, required growth, and achievement flag safely."""
    out = df.copy()
    t = pd.to_numeric(out[target_col], errors="coerce")
    a = pd.to_numeric(out[actual_col], errors="coerce")

    out["attainment_reason"] = "OK"
    out.loc[t.isna() | (t <= 0), "attainment_reason"] = "INVALID_OR_ZERO_TARGET"
    out.loc[a.isna() & (out["attainment_reason"] == "OK"), "attainment_reason"] = "MISSING_ACTUAL"

    out["attainment_pct"] = np.where((t > 0) & a.notna(), np.round(100.0 * a / t, 2), np.nan)
    out["achieved"] = np.where((t > 0) & a.notna(), a >= t, np.nan)

    if expected_col and expected_col in out.columns:
        e = pd.to_numeric(out[expected_col], errors="coerce")
        out["target_difficulty"] = np.where((e > 0) & (t > 0), np.round(t / e, 4), np.nan)
    else:
        out["target_difficulty"] = np.nan

    if prev_sales_col and prev_sales_col in out.columns:
        p = pd.to_numeric(out[prev_sales_col], errors="coerce")
        out["required_growth_pct"] = np.where((p > 0) & (t > 0), np.round(100.0 * (t - p) / p, 2), np.nan)
    else:
        out["required_growth_pct"] = np.nan

    return out


def add_review_flags(
    df: pd.DataFrame,
    prob_col: str = "prob_achieve",
    low_thr: float = 0.25,
    high_thr: float = 0.85,
) -> pd.DataFrame:
    """Flag targets for managerial review only (not proof of unfairness)."""
    out = df.copy()
    if prob_col not in out.columns:
        out["review_flag"] = "NO_PROB_AVAILABLE"
        return out
    p = pd.to_numeric(out[prob_col], errors="coerce")
    out["review_flag"] = "NORMAL"
    out.loc[p.isna(), "review_flag"] = "NO_PROB_AVAILABLE"
    out.loc[p < low_thr, "review_flag"] = "REVIEW_LOW_PROB"
    out.loc[p > high_thr, "review_flag"] = "REVIEW_HIGH_PROB"
    return out


def run_fairness_diagnostics(
    eval_df: pd.DataFrame,
    group_col: str = "region",
    target_col: str = "target",
    actual_col: str = "actual_sales",
    expected_col: str = "expected_sales",
    prev_sales_col: str = "lag_1_sales",
    low_prob_thr: float = 0.25,
    high_prob_thr: float = 0.85,
) -> Dict[str, Any]:
    """Run comprehensive fairness diagnostics across regions and continuous predictors."""
    df = compute_attainment_metrics(
        eval_df,
        target_col=target_col,
        actual_col=actual_col,
        expected_col=expected_col,
        prev_sales_col=prev_sales_col,
    )
    if "prob_achieve" in df.columns:
        df = add_review_flags(df, "prob_achieve", low_prob_thr, high_prob_thr)

    valid = df[df["attainment_pct"].notna()].copy()
    if valid.empty:
        return {"status": "INSUFFICIENT_DATA", "reason": "No rows with valid actual & positive target"}

    # 1. Group summary (territory-weighted & sales-weighted)
    group_rows: List[Dict[str, Any]] = []
    groups_arrays: List[np.ndarray] = []
    for g_val, grp in valid.groupby(group_col):
        vals = grp["attainment_pct"].to_numpy(dtype=float)
        groups_arrays.append(vals)
        w = pd.to_numeric(grp[actual_col], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        sw_mean = float(np.sum(vals * w) / np.sum(w)) if np.sum(w) > 0 else float(np.mean(vals))
        ach_rate = float(np.mean(grp["achieved"].astype(float))) * 100.0
        mean_diff = float(grp["target_difficulty"].mean()) if grp["target_difficulty"].notna().any() else None
        group_rows.append(
            {
                group_col: str(g_val),
                "n": int(len(grp)),
                "mean_attainment_pct": round(float(np.mean(vals)), 2),
                "median_attainment_pct": round(float(np.median(vals)), 2),
                "sales_weighted_attainment_pct": round(sw_mean, 2),
                "std_attainment_pct": round(float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0, 2),
                "achievement_rate_pct": round(ach_rate, 1),
                "mean_target_difficulty": round(mean_diff, 4) if mean_diff is not None else None,
            }
        )

    group_summary = sorted(group_rows, key=lambda r: r["mean_attainment_pct"])
    max_gap = round(group_summary[-1]["mean_attainment_pct"] - group_summary[0]["mean_attainment_pct"], 2) if len(group_summary) >= 2 else 0.0

    # 2. Cross-section tests (Kruskal-Wallis robust non-parametric + one-way ANOVA + eta^2 effect size)
    kw_stat, kw_p, anova_f, anova_p, eta_sq = None, None, None, None, None
    if len(groups_arrays) >= 2 and all(len(g) >= 2 for g in groups_arrays):
        try:
            kw_s, kw_pv = stats.kruskal(*groups_arrays)
            kw_stat, kw_p = round(float(kw_s), 4), round(float(kw_pv), 6)
        except Exception:
            pass
        try:
            f_s, f_pv = stats.f_oneway(*groups_arrays)
            anova_f, anova_p = round(float(f_s), 4), round(float(f_pv), 6)
            grand_mean = float(valid["attainment_pct"].mean())
            ss_between = sum(len(g) * (float(np.mean(g)) - grand_mean) ** 2 for g in groups_arrays)
            ss_total = float(np.sum((valid["attainment_pct"].to_numpy(dtype=float) - grand_mean) ** 2))
            eta_sq = round(ss_between / ss_total, 4) if ss_total > 0 else 0.0
        except Exception:
            pass

    # 3. Exploratory correlations (Pearson & Spearman)
    corr_results = []
    for col in [prev_sales_col, "lag_growth_pct", "yoy_growth_pct", "market_potential", "competition_index", "capacity_hours"]:
        if col and col in valid.columns:
            sub = valid[["attainment_pct", col]].dropna()
            if len(sub) >= 5 and sub[col].nunique() > 1:
                pr, pp = stats.pearsonr(sub[col], sub["attainment_pct"])
                sr, sp = stats.spearmanr(sub[col], sub["attainment_pct"])
                corr_results.append(
                    {
                        "feature": col,
                        "n": int(len(sub)),
                        "pearson_r": round(float(pr), 4),
                        "pearson_p": round(float(pp), 6),
                        "spearman_rho": round(float(sr), 4),
                        "spearman_p": round(float(sp), 6),
                    }
                )

    # 4. Regression with region + numeric predictors (+ quarter effects if multiple quarters)
    reg_summary: Dict[str, Any] = {"status": "SKIPPED"}
    try:
        reg_cols = [c for c in [prev_sales_col, "yoy_growth_pct", "market_potential", "competition_index", "capacity_hours"] if c and c in valid.columns]
        if len(valid) >= 12 and reg_cols:
            work = valid.copy()
            terms = [f"C({group_col})"]
            for c in reg_cols:
                s = pd.to_numeric(work[c], errors="coerce")
                if s.notna().sum() >= 10 and s.std() > 0:
                    work[f"_z_{c}"] = (s - s.mean()) / s.std()
                    terms.append(f"_z_{c}")
            if "quarter_start" in work.columns and work["quarter_start"].nunique() > 1:
                terms.append("C(quarter_start)")
            formula = "attainment_pct ~ " + " + ".join(terms)
            model = smf.ols(formula, data=work.dropna(subset=["attainment_pct"])).fit()
            if "territory_id" in work.columns and work["territory_id"].nunique() >= 5:
                groups_id = work.loc[model.resid.index, "territory_id"]
                model = smf.ols(formula, data=work.dropna(subset=["attainment_pct"])).fit(
                    cov_type="cluster", cov_kwds={"groups": groups_id}
                )
            pvals = model.pvalues.to_dict()
            names = list(pvals.keys())
            raw_ps = [float(pvals[k]) for k in names]
            _, fdr_ps, _, _ = multipletests(raw_ps, method="fdr_bh")
            ci = model.conf_int()
            coefs = []
            for k, adj_p in zip(names, fdr_ps):
                coefs.append(
                    {
                        "term": k,
                        "coef": round(float(model.params[k]), 3),
                        "se": round(float(model.bse[k]), 3),
                        "ci_low": round(float(ci.loc[k, 0]), 3),
                        "ci_high": round(float(ci.loc[k, 1]), 3),
                        "p_value": round(float(model.pvalues[k]), 6),
                        "p_value_fdr_bh": round(float(adj_p), 6),
                    }
                )
            reg_summary = {
                "status": "OK",
                "n_obs": int(model.nobs),
                "r_squared": round(float(model.rsquared), 4),
                "adj_r_squared": round(float(model.rsquared_adj), 4),
                "clustered_by": "territory_id" if "territory_id" in work.columns and work["territory_id"].nunique() >= 5 else "none",
                "coefficients": coefs,
            }
    except Exception as exc:
        reg_summary = {"status": "ERROR", "reason": str(exc)}

    # Note: non-significant result never proves fairness
    underpowered = len(valid) < 25
    flag_counts = valid["review_flag"].value_counts().to_dict() if "review_flag" in valid.columns else {}

    return {
        "status": "OK",
        "n_valid_rows": int(len(valid)),
        "underpowered": underpowered,
        "overall_mean_attainment_pct": round(float(valid["attainment_pct"].mean()), 2),
        "overall_std_attainment_pct": round(float(valid["attainment_pct"].std(ddof=1)) if len(valid) > 1 else 0.0, 2),
        "overall_achievement_rate_pct": round(float(valid["achieved"].astype(float).mean() * 100.0), 1),
        "max_regional_mean_gap_pct": max_gap,
        "group_summary": group_summary,
        "anova": {"f_stat": anova_f, "p_value": anova_p, "eta_squared": eta_sq},
        "kruskal_wallis": {"h_stat": kw_stat, "p_value": kw_p},
        "correlations": corr_results,
        "regression": reg_summary,
        "review_flag_counts": flag_counts,
        "interpretation_note": (
            "Flags and statistical tests highlight systematic differences for managerial review only. "
            "A non-significant p-value does NOT prove fairness. Applying alternative targets to "
            "historical sales is a fixed-sales simulation and cannot prove causal rep response."
        ),
    }
