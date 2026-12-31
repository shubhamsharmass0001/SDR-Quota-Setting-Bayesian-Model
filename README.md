# Sales Target Setting, Bayesian Forecasting & Fairness Testing

**Reproducible Territory-Level Quota Allocation, Hierarchical PyMC Forecasting & Statistical Fairness Testing — Integrated with Project 1 (`sfe_v1`)**

**[Open the interactive dashboard ↗](https://shubhamsharmass0001.github.io/SDR-Quota-Setting-Bayesian-Model/)** · [Full Streamlit app](https://quotaplan-sdr-ss.streamlit.app/)

Explore sales and quota attainment across 50 synthetic territories. Expand a region to see how its quota was calculated, or open **Quota planning** to try different weights.

[![QuotaPlan sales report for Q4 2024 showing sales, regional attainment, and Southeast quota components](docs/quotaplan-dashboard.png)](https://shubhamsharmass0001.github.io/SDR-Quota-Setting-Bayesian-Model/)

### [Open the Risk lab](https://shubhamsharmass0001.github.io/SDR-Quota-Setting-Bayesian-Model/#risk)

Try Q4 2024 with a 60% desired hit chance. The combined territory thresholds are $3,093,600.89, while the national goal is $3,670,444.34. Keeping the goal fixed requires another $576,843.45 in quotas. The suggested plan shows what this means for each territory. Select **Competitor entry**, choose **Northeast** and open **T001** to inspect the change. Download the recommendations to compare scenarios. The active allocation remains unchanged.

| Question | How the Risk lab answers it |
|---|---|
| Can we reach the national goal? | Monte Carlo simulation sums sales across territories within each of 2,000 joint posterior predictive draws. It reports the hit rate and the central 80% sales interval. |
| What if conditions change? | Demand, competitor and capacity scenarios apply an explicit sales percentage to a region or the whole country. These are user assumptions. The model does not estimate their causal effects. |
| What quota fits a desired probability? | The optimizer starts from each territory’s empirical sales threshold for the requested chance. It minimizes the sum of squared quota changes divided by each territory’s squared 80% interval width, subject to nonnegative quotas and the fixed budget. Largest remainders reconcile cents. The final probability may differ from the request. |
| Is opportunity comparable? | Bayesian fairness compares regional mean hit chances and estimates how often a region trails the remaining territories by more than 10 percentage points under recommended quotas. This review threshold does not establish bias. |
| Are probabilities reliable? | Calibration groups earlier default-plan forecasts into five probability bands and compares predicted chances with realized hit rates. The Brier score averages squared errors. The selected quarter and later outcomes are excluded. |
| Why this target? | Select any territory to see approximate contributions from original allocation weights, shock impact, probability threshold, budget adjustment and revised chance. |

The lab uses the bundled synthetic forecasts. Each fourth draw from the original 8,000 is retained in matching order across territories. The full Forecasts view uses all draws. To rebuild joint samples from original fits, run `python -m src.app.risk` with the original historical files in `.cache/history` and the bundled Q4 fit. Sorted marginal samples alone cannot recover joint draws. Run `node tests/risk.cjs` and `python -m pytest -q` to check the implementation.

> **Attribution & Disclaimer:** Extends [`AKapett/SDR_Quota_Setting_Bayesian_Model`](https://github.com/AKapett/SDR_Quota_Setting_Bayesian_Model) while preserving the original notebook ([`SDR  Quota Forecasting & Rep Bayesian.ipynb`](SDR%20%20Quota%20Forecasting%20%26%20Rep%20Bayesian.ipynb)) and [Tableau Public Story](https://public.tableau.com/views/SDRQuarterlyIntelligence-Performance-Trends/Story1?:language=en-US&:sid=&:redirect=auth&:display_count=n&:origin=viz_share_link). Original Kaggle source: [Salesforce Sales Quota Data](https://www.kaggle.com/datasets/rahuldhanola/salesforce-sales-quota-data).  
> All bundled/integrated runs use **100% synthetic data** and pseudonymous IDs (`T001..T050`). This is an independent portfolio simulation, not an internal company framework.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![PyMC](https://img.shields.io/badge/Bayesian-PyMC%20%2B%20ArviZ-orange)
![Statsmodels](https://img.shields.io/badge/Fairness-Statsmodels-navy)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)

---

## Architecture Diagram

```mermaid
flowchart LR
    P1["Project 1: ../Pharma-SFE-Territory-Optimization/exports/sfe_v1"] --> DL["src/quota/data_loader.py (Schema Check + Synthetic Fallback)"]
    UP["CSV/XLSX Upload"] --> DL
    DL --> FEAT["src/quota/features.py (Point-in-Time, Zero Leakage)"]
    FEAT --> ALLOC["src/quota/allocation.py (Benchmark + 40/30/20/10 + Overrides)"]
    FEAT --> BAYES["src/quota/bayesian.py (PyMC Hierarchical log1p Normal)"]
    ALLOC --> FAIR["src/quota/fairness.py (ANOVA, Kruskal, Clustered OLS + FDR)"]
    BAYES --> FAIR
    FEAT --> BT["src/quota/backtest.py (Rolling-Origin Backtest + Sensitivity)"]
    ALLOC --> AST["src/quota/assistant.py (Deterministic Question Router)"]
    ALLOC --> API["src/api/main.py (FastAPI)"]
    FAIR --> API
    BT --> API
    AST --> API
    ALLOC --> PLAN["src/app/planning.py"]
    BAYES --> PLAN
    FAIR --> PLAN
    BT --> PLAN
    PLAN --> UI["QuotaPlan · Streamlit workspace"]
    AST --> UI
```

---

## Quick Start

```bash
cd SDR-Quota-Setting-Bayesian-Model

# 1. Setup virtual environment
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

# 2. One-command pipeline (imports Project 1 sfe_v1 automatically when present)
.venv/bin/python -m src.quota.pipeline --mode auto --bayes-mode full --seed 42

# 3. Run acceptance & integration tests
.venv/bin/pytest -v

# 4. Launch FastAPI backend (http://127.0.0.1:8000/docs)
.venv/bin/uvicorn src.api.main:app --reload --port 8000

# 5. Launch Streamlit dashboard in a separate terminal (http://localhost:8501)
.venv/bin/streamlit run src/app/dashboard.py
```

---

## QuotaPlan workspace

Run the Streamlit command above from the project root. The dashboard uses the Python planning modules directly and works independently of the API. The workspace requires Streamlit 1.52.2 or later. Figtree and Lucide assets and their licenses are in `src/app/assets`.

- In **Sales report**, expand a region to see its quota components and sales trend. Select **Total sales** for the quarterly or yearly overview. Use **Compare** to show changes since the prior quarter.
- Use **Dark mode** in the header (the moon icon on phones) to switch themes. Your browser remembers the choice. The star saves a page in **Starred** on this browser.
- In **Allocation**, enter the national goal, select a preset or adjust the weights to 100%, then choose **Apply plan**. The current session uses that plan across the dashboard, analytics, forecast probabilities, fairness and assistant. Changing the quarter restores its historical goal.
- In **Territories** (Analytics), filter by region and attainment, select a territory to inspect it, or export the matching rows. Near target covers 80% to under 100% attainment. The overview groups Northwest, West and Southwest as Western and Northeast and Southeast as Eastern.
- **Forecasts** shows saved results for the selected quarter in the public demo. In the full local installation, **Run forecast** starts sampling for quarters without cached draws. Treat results with a convergence warning as preliminary.
- **Backtesting** compares the default methods across historical quarters. The sensitivity table uses the selected quarter and goal.
- **Data quality** validates CSV/XLSX uploads. The preview leaves the active dataset unchanged. The full local installation also supports switching datasets.

### Browser demo

The GitHub Pages link opens the latest report directly in the browser. It includes all 15 quarters, five allocation presets, the five built-in assistant questions, and CSV exports. Use Streamlit for custom weights and goals, free-text questions, and file validation.

To refresh the static site from the project root, run `.venv/bin/python -m src.app.build_pages` using the full environment. Publish the contents of `.cache/pages/` on the `gh-pages` branch. The builder uses the bundled synthetic reports only.

### How the live demo stays responsive

Streamlit Community Cloud uses `src/app/requirements.txt` on Python 3.14. This installation serves precomputed reports for the synthetic panel. Opening the dashboard and switching between default quarterly reports require no model fitting, backtesting, or regression analysis. Custom quota changes still recalculate allocations, probabilities, and fairness using the matching quarter's predictive samples. Only the public reports are shared between sessions.

To preview the same behavior locally with the full installation, run `QUOTAPLAN_DEMO=1 .venv/bin/streamlit run src/app/dashboard.py`. To refresh the bundled reports, run `.venv/bin/python -m src.app.demo` in the full environment, then run the tests. The builder reuses the existing Q4 2024 forecast, fits missing historical quarters locally, and verifies that every saved predictive value is preserved to the cent. Commit the updated files in `src/app/demo/` together. The full local installation uses the root `requirements.txt`.

## Forecast diagnostics

The model integrates the Gaussian region and territory intercepts out of the sampling likelihood. It restores their joint conditional draws for each posterior sample before forecasting. This preserves the nested log-sales model and its priors.

The pipeline, dashboard and API default to `full` with four chains, 1,500 tuning steps and 2,000 retained draws per chain. The optional `smoke` mode uses four shorter chains. The diagnostic gate checks the coefficients, scales, regional and territory effects, and forecast log means. It requires maximum rank-normalized R-hat below 1.01, minimum bulk and tail effective sample sizes of at least 400, and zero divergences or tree-depth limit hits. The checks use unrounded values.

The local forecast cache includes the model version, sampler settings, training values, geography and quarter-specific planning inputs. Changing a quota reuses the same draws and recalculates success probabilities. To recreate the committed reports, use `--mode synthetic --bayes-mode full --seed 42` with Python 3.12.

## Example API Requests

```bash
curl http://127.0.0.1:8000/health

curl -X POST http://127.0.0.1:8000/allocate \
  -H "Content-Type: application/json" \
  -d '{"cutoff_quarter":"2024-10-01"}'

curl -X POST http://127.0.0.1:8000/fairness \
  -H "Content-Type: application/json" \
  -d '{"cutoff_quarter":"2024-10-01","group_col":"region"}'

curl -X POST http://127.0.0.1:8000/backtest \
  -H "Content-Type: application/json" \
  -d '{"min_train_quarters":8}'

curl -X POST http://127.0.0.1:8000/insights \
  -H "Content-Type: application/json" \
  -d '{"question":"What changes if market potential gets 40% weight?","cutoff_quarter":"2024-10-01"}'
```

---

## Core Formulas & Assumptions

- **Original Benchmark:** `0.60 × recent_q + 0.40 × last_8q_avg`, capped at `±35%` of **recent actuals** (rescaled separately to match `total_goal`).
- **Proposed 4-Factor Allocator:** `Target_i = total_goal × Σ(weight_k × x_ik / Σ_j x_jk)` with default weights `0.40 historical_sales + 0.30 market_potential + 0.20 growth_opportunity + 0.10 capacity`. Rounding residuals allocated deterministically for exact reconciliation.
- **Hierarchical Bayesian Forecast:** Non-centered `Global → Region → Territory` intercept on `log1p(sales)` with `market_potential`, `capacity_hours`, and quarterly seasonality; scalers fit strictly on training data before `cutoff_quarter`.
- **Success Probability:** `P(sales ≥ target) = mean(predictive_draws ≥ target)`.
- **Fairness Metrics:** `attainment = 100 × actual / target`, `difficulty = target / expected_sales`, `required_growth = 100 × (target − lag_1_sales) / lag_1_sales`.

---

## Documentation & Reports

- Notebook audit & `sfe_v1` integration check: [`docs/data_audit.md`](docs/data_audit.md)
- Business report & honest negative findings: [`reports/business_report.md`](reports/business_report.md)
- Full computed summary JSON: [`reports/run_summary.json`](reports/run_summary.json)
- Tableau-compatible export: `exports/tableau_territory_quota_plan.csv`

---

## Earlier Project 1 integration example

The [historical Project 1 report](reports/project1_historical_report.md) describes a separate synthetic dataset and a previous sampler. The [current report](reports/business_report.md) uses the standalone panel.

> *"When I integrated Project 1's `sfe_v1` dataset into the `40/30/20/10` target allocator and ran an 8-quarter rolling-origin backtest, I discovered the proposed weights **increased** attainment dispersion (`69.4%` vs `53.3%` for the rescaled original benchmark) and flagged `10` territories as `REVIEW_LOW_PROB`. Tracing the cause showed Project 1's `10` zero-rep territories had zero sales but positive `market_potential` and `opportunity_gap` — so mixing in potential without gating on capacity assigned unattainable quotas. Dropping `growth_opportunity` (`no_growth_gap`) cut dispersion from `63.6%` to `53.4%`, and our territory-clustered OLS confirmed the effect was driven by `lag_1_sales` (`p_FDR = 0.006`), not regional bias."*
