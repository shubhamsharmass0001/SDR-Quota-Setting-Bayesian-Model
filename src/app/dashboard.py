"""Streamlit Planning Dashboard for Project 2: Quota Setting, Bayesian Forecasting & Fairness.

Run locally:
    streamlit run src/app/dashboard.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st

from src.quota.allocation import allocate_weighted_goal, compute_original_notebook_benchmark, derive_historical_goal
from src.quota.assistant import answer_planning_question
from src.quota.backtest import run_rolling_backtest, run_weight_sensitivity
from src.quota.bayesian import fit_hierarchical_bayesian_forecast, summarize_predictive_draws
from src.quota.config import REPORTS_DIR, WEIGHT_PRESETS, QuotaConfig
from src.quota.data_loader import load_active_dataset, propose_period_mapping, validate_imported_period
from src.quota.fairness import add_review_flags, compute_attainment_metrics, run_fairness_diagnostics
from src.quota.features import build_point_in_time_features


st.set_page_config(
    page_title="Sales Quota Setting, Bayesian Forecasting & Fairness",
    page_icon="🎯",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def get_dataset(mode: str = "auto"):
    return load_active_dataset(mode=mode, config=QuotaConfig())


st.title("Sales Target Setting, Bayesian Forecasting & Fairness Testing")
st.warning(
    "**SYNTHETIC PORTFOLIO SIMULATION** — Integrated with Project 1 `sfe_v1` export when present "
    "(standalone synthetic fallback otherwise). Pseudonymous IDs only. Not an internal company framework."
)

with st.sidebar:
    st.header("Planning Controls")
    mode = st.selectbox("Data Source Mode", ["auto", "sfe_v1", "synthetic"])
    ds = get_dataset(mode)
    quarters = sorted(ds.territory_period["quarter_start"].unique().tolist())
    eval_q = st.selectbox("Target Quarter", quarters, index=len(quarters) - 1)
    st.markdown(f"**Active Source:** `{ds.source_mode}`")
    st.markdown(f"**Territories:** `{len(ds.territories)}` | **Quarters:** `{len(quarters)}`")
    st.divider()
    preset = st.selectbox("Weight Preset", list(WEIGHT_PRESETS.keys()))
    w_def = WEIGHT_PRESETS[preset]
    w_hist = st.slider("Historical Sales Weight", 0.0, 1.0, float(w_def["historical_sales"]), 0.05)
    w_pot = st.slider("Market Potential Weight", 0.0, 1.0, float(w_def["market_potential"]), 0.05)
    w_gap = st.slider("Growth Opportunity Weight", 0.0, 1.0, float(w_def["growth_opportunity"]), 0.05)
    w_cap = st.slider("Capacity Weight", 0.0, 1.0, float(w_def["capacity"]), 0.05)
    w_sum = w_hist + w_pot + w_gap + w_cap
    st.caption(f"Weight sum: **{w_sum:.2f}** (must equal 1.00)")

feats = build_point_in_time_features(ds.territories, ds.territory_period, cutoff_quarter=eval_q)
default_goal = derive_historical_goal(feats, growth_assumption=0.05)

tabs = st.tabs([
    "1. Data Quality",
    "2. Forecast Uncertainty",
    "3. Allocation Simulator",
    "4. Fairness Diagnostics",
    "5. Backtesting",
    "6. Management Summary",
])

# ── Tab 1: Data Quality & Importer ────────────────────────────────────────────
with tabs[0]:
    st.subheader("Data Quality, sfe_v1 Manifest & Importer")
    con = ds.to_duckdb()
    recon_df = con.execute("SELECT * FROM v_sales_reconciliation").df()
    con.close()
    c1, c2, c3 = st.columns(3)
    c1.metric("Territories", len(ds.territories))
    c2.metric("Territory-Quarter Rows", len(ds.territory_period))
    c3.metric("Assigned Target Null %", f"{ds.territory_period['assigned_target'].isna().mean()*100:.1f}%")
    st.dataframe(recon_df, use_container_width=True, hide_index=True)
    with st.expander("View Active Manifest JSON"):
        st.json(ds.manifest)

    st.divider()
    st.markdown("#### Real-File CSV/XLSX Importer (Preview & Reject Report)")
    up = st.file_uploader("Upload territory_period CSV or XLSX", type=["csv", "xlsx"])
    if up is not None:
        raw_up = pd.read_csv(up) if up.name.lower().endswith(".csv") else pd.read_excel(up)
        prop = propose_period_mapping(raw_up)
        st.json(prop)
        mapping = {**prop["exact_matches"], **prop["alias_matches"]}
        if st.button("Validate Uploaded File"):
            res = validate_imported_period(raw_up, mapping)
            st.json(res["summary"])
            if not res["rejected_df"].empty:
                st.dataframe(res["rejected_df"], use_container_width=True, hide_index=True)

# ── Tab 2: Forecast Uncertainty ───────────────────────────────────────────────
with tabs[1]:
    st.subheader("Hierarchical Bayesian Sales Forecast (PyMC + ArviZ)")
    summary_path = REPORTS_DIR / "run_summary.json"
    if summary_path.exists():
        rs = json.loads(summary_path.read_text(encoding="utf-8"))
        st.markdown("**Cached Latest Pipeline Diagnostics**")
        st.json(rs.get("bayesian_diagnostics", {}))
    rec_path = REPORTS_DIR / "territory_recommendations.csv"
    if rec_path.exists():
        rec_df = pd.read_csv(rec_path)
        if rec_df["forecast_median"].notna().any():
            fig_pi = px.scatter(
                rec_df,
                x="forecast_median",
                y="target_proposed",
                color="review_flag",
                hover_data=["territory_id", "region", "pi80_low", "pi80_high", "prob_achieve"],
                title="Forecast Median vs. Proposed Target (with Review Flags)",
            )
            st.plotly_chart(fig_pi, use_container_width=True)
            st.dataframe(
                rec_df[["territory_id", "region", "forecast_median", "pi80_low", "pi80_high", "pi95_low", "pi95_high", "prob_achieve", "review_flag"]],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.info("Run `python -m src.quota.pipeline` to generate cached Bayesian forecast intervals.")

# ── Tab 3: Allocation Simulator ───────────────────────────────────────────────
with tabs[2]:
    st.subheader("Target Allocation Simulator")
    goal_input = st.number_input("Fixed National / Business-Unit Goal (USD)", min_value=1000.0, value=float(default_goal), step=10000.0)
    weights = {
        "historical_sales": w_hist,
        "market_potential": w_pot,
        "growth_opportunity": w_gap,
        "capacity": w_cap,
    }
    try:
        bench_df = compute_original_notebook_benchmark(feats, total_goal=float(goal_input))
        alloc_df, meta = allocate_weighted_goal(bench_df, total_goal=float(goal_input), weights=weights)
        m1, m2, m3 = st.columns(3)
        m1.metric("Pre-Round Total", f"${meta['pre_round_total']:,.2f}")
        m2.metric("Post-Round Total", f"${meta['post_round_total']:,.2f}")
        m3.metric("Reconciled", "YES" if meta["reconciled"] else "NO")

        reg_filter = st.multiselect("Filter Display Regions (does NOT redistribute goal)", sorted(alloc_df["region"].unique().tolist()), default=sorted(alloc_df["region"].unique().tolist()))
        disp = alloc_df[alloc_df["region"].isin(reg_filter)]
        fig_at = px.scatter(
            disp,
            x="lag_1_sales",
            y="target_proposed",
            color="region",
            hover_data=["territory_id", "benchmark_target_rescaled", "combined_share"],
            title="Previous Quarter Sales vs. Proposed Target",
        )
        st.plotly_chart(fig_at, use_container_width=True)
        st.dataframe(
            disp[["territory_id", "region", "lag_1_sales", "benchmark_target_rescaled", "target_pre_round", "target_proposed", "combined_share"]],
            use_container_width=True,
            hide_index=True,
        )
        st.download_button(
            "Download Allocation CSV",
            alloc_df.to_csv(index=False).encode("utf-8"),
            file_name=f"quota_allocation_{eval_q}.csv",
            mime="text/csv",
        )
    except ValueError as exc:
        st.error(f"Invalid allocation parameters: {exc}")

# ── Tab 4: Fairness Diagnostics ───────────────────────────────────────────────
with tabs[3]:
    st.subheader("Target Fairness Diagnostics")
    try:
        bench_df = compute_original_notebook_benchmark(feats, total_goal=float(default_goal))
        alloc_f, _ = allocate_weighted_goal(bench_df, total_goal=float(default_goal), weights=weights)
        alloc_f["target"] = alloc_f["target_proposed"]
        alloc_f["actual_sales"] = alloc_f["actual_sales_eval_only"]
        alloc_f["expected_sales"] = alloc_f["benchmark_forecast_raw"]
        fair = run_fairness_diagnostics(alloc_f, group_col="region")
        if fair["status"] == "OK":
            f1, f2, f3 = st.columns(3)
            f1.metric("Mean Attainment", f"{fair['overall_mean_attainment_pct']:.1f}%")
            f2.metric("Achievement Rate", f"{fair['overall_achievement_rate_pct']:.1f}%")
            f3.metric("Max Regional Gap", f"{fair['max_regional_mean_gap_pct']:.1f} pp")
            st.dataframe(pd.DataFrame(fair["group_summary"]), use_container_width=True, hide_index=True)
            st.caption(fair["interpretation_note"])
            if fair["regression"].get("status") == "OK":
                st.markdown("#### Regression Coefficients (Clustered SE, FDR-adjusted)")
                st.dataframe(pd.DataFrame(fair["regression"]["coefficients"]), use_container_width=True, hide_index=True)
        else:
            st.info(fair.get("reason", "Insufficient data for fairness diagnostics."))
    except Exception as exc:
        st.error(str(exc))

# ── Tab 5: Backtesting ────────────────────────────────────────────────────────
with tabs[4]:
    st.subheader("Rolling-Origin Backtesting & Weight Sensitivity")
    bt = run_rolling_backtest(ds.territories, ds.territory_period, min_train_quarters=8, weights=WEIGHT_PRESETS["proposed_default"])
    if bt["status"] == "OK":
        st.markdown("#### Forecast Accuracy (Separate from Quota Fairness)")
        st.dataframe(pd.DataFrame(bt["forecast_accuracy"]), use_container_width=True, hide_index=True)
        st.markdown("#### Quota Method Fairness Comparison (Fixed-Sales Simulation)")
        st.dataframe(pd.DataFrame(bt["quota_method_comparison"]), use_container_width=True, hide_index=True)
        st.markdown("#### Weight Sensitivity (Current Evaluation Quarter)")
        st.dataframe(pd.DataFrame(run_weight_sensitivity(feats, total_goal=float(default_goal))), use_container_width=True, hide_index=True)
    else:
        st.info(bt.get("reason"))

# ── Tab 6: Management Summary & Question Assistant ────────────────────────────
with tabs[5]:
    st.subheader("Deterministic Planning Assistant")
    sample_q = st.selectbox(
        "Sample Question",
        [
            "Which territories have the hardest targets?",
            "Which regions repeatedly miss targets?",
            "How is previous sales volume associated with attainment?",
            "What changes if market potential gets 40% weight?",
            "Which targets warrant review?",
        ],
    )
    user_q = st.text_input("Ask a question (deterministic analytics only)", value=sample_q)
    if st.button("Answer Question"):
        bench_df = compute_original_notebook_benchmark(feats, total_goal=float(default_goal))
        alloc_q, _ = allocate_weighted_goal(bench_df, total_goal=float(default_goal), weights=WEIGHT_PRESETS["proposed_default"])
        alloc_q["expected_sales"] = alloc_q["benchmark_forecast_raw"]
        ans = answer_planning_question(user_q, alloc_q, total_goal=float(default_goal), period_label=eval_q)
        if ans["supported"]:
            st.success(ans["answer"])
            if ans["evidence"]:
                st.dataframe(pd.DataFrame(ans["evidence"]), use_container_width=True, hide_index=True)
        else:
            st.warning(ans["answer"])
