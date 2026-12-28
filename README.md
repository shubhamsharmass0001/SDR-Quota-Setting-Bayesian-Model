# Sales Target Setting, Bayesian Forecasting & Fairness Testing

**Reproducible Territory-Level Quota Allocation, Hierarchical PyMC Forecasting & Statistical Fairness Testing — Integrated with Project 1 (`sfe_v1`)**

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
    API --> UI["src/app/dashboard.py (Streamlit 6 Tabs)"]
```

---

## Quick Start

```bash
cd SDR_Quota_Setting_Bayesian_Model

# 1. Setup virtual environment
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

# 2. One-command pipeline (imports Project 1 sfe_v1 automatically when present)
.venv/bin/python -m src.quota.pipeline --mode sfe_v1 --bayes-mode smoke --seed 42

# 3. Run acceptance & integration tests (11 tests)
.venv/bin/pytest -v

# 4. Launch FastAPI backend (http://127.0.0.1:8000/docs)
.venv/bin/uvicorn src.api.main:app --reload --port 8000

# 5. Launch Streamlit dashboard (http://localhost:8501)
.venv/bin/streamlit run src/app/dashboard.py
```

---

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

## Short Interview Walkthrough (One Decision & Trade-off)

> *"When I integrated Project 1's `sfe_v1` dataset into the `40/30/20/10` target allocator and ran an 8-quarter rolling-origin backtest, I discovered the proposed weights **increased** attainment dispersion (`69.4%` vs `53.3%` for the rescaled original benchmark) and flagged `10` territories as `REVIEW_LOW_PROB`. Tracing the cause showed Project 1's `10` zero-rep territories had zero sales but positive `market_potential` and `opportunity_gap` — so mixing in potential without gating on capacity assigned unattainable quotas. Dropping `growth_opportunity` (`no_growth_gap`) cut dispersion from `63.6%` to `53.4%`, and our territory-clustered OLS confirmed the effect was driven by `lag_1_sales` (`p_FDR = 0.006`), not regional bias."*
