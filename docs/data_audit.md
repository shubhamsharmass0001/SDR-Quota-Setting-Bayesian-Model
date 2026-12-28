# Data Audit & Gap Analysis — Project 2 (Sales Target Setting, Bayesian Forecasting & Fairness Testing)

**Repository:** `https://github.com/AKapett/SDR_Quota_Setting_Bayesian_Model`  
**Audit Date:** 2026-12-28  
**Disclaimer:** This repository is an **independent portfolio simulation**. It does **not** use Dr. Reddy's internal data, policies, or results.

---

## 1. Original Repository Assets

| Path | Role | Status |
|---|---|---|
| `SDR  Quota Forecasting & Rep Bayesian.ipynb` | Original 38-cell Jupyter notebook (SDR quota forecast + per-rep PyMC Normal draw) | Preserved unchanged |
| `README.md` | Original project overview + Tableau Public link + Kaggle dataset link | Extended (preserving original attribution & Tableau link) |

### Missing Source Data
- The original notebook executes `pd.read_csv('salesforce data.csv')` (external Kaggle dataset). That CSV is **not** present in this repository.
- Consequently, this implementation supports:
  1. **Project 1 `sfe_v1` Integration (Primary):** imports `../Pharma-SFE-Territory-Optimization/exports/sfe_v1/` (`territories.csv`, `territory_period.csv`, `manifest.json`) — **50 territories × 16 quarters = 800 rows** (`2021-01-01 .. 2024-10-01`).
  2. **Standalone Offline Synthetic Demo:** deterministic 50-territory × 16-quarter generator (`seed=42`) requiring zero external repos or API keys.
  3. **Known-Bias & Neutral Control Fixtures:** separate synthetic validation fixtures (never used as evidence of real-world bias).
  4. **CSV/XLSX Real-File Importer:** explicit aliases, fuzzy suggestions requiring confirmation, validation, and reject reporting.

---

## 2. Original Notebook Audit vs. README Claims

| Item | README Claim | Actual Notebook Code | Match / Difference |
|---|---|---|---|
| Territory forecast weights | 60% Q2 actuals + 40% 8-quarter average | `w_recent = 0.6`, `w_avg = 0.4` on `last_8` (`tail(8)`) | **Exact match** |
| ±35% cap reference | "Applied ±35% cap to avoid extreme shifts" | `cap_limit = 0.35` applied relative to **recent actuals** (`recent_weekly_sales`), not the 8-quarter average | **Clarified** (important distinction vs. average) |
| Rep contribution rule | `Q2 contribution × Q3 territory forecast` | `rep_sales_q2 / prev_weekly_sales * forecast_sales` | **Exact match** |
| Rep weighted average | "weighted average sales per SDR" | `0.7 * avg_recent_2_positive_quarters + 0.3 * avg_older_positive_quarters` | **Confirmed** |
| Bayesian model | `sales ~ Normal(mu=weighted_avg_sales, sigma=std or fallback)` | Cell 3 / 36 fits a **prior-only** `pm.Normal("sales", mu=mu, sigma=std)` with `fallback_std_ratio = 0.25` for a single hard-coded rep — **no likelihood, no hierarchical pooling, no scalers, no R-hat/PPC checks** | **Major gap** — replaced with a true hierarchical Bayesian model across territories & regions (while keeping the original heuristic as a named benchmark) |
| Pseudonymization | — | Notebook filters specific rep strings (`elissa sanders`, `deepak ramirez`) | New modules use **pseudonymous IDs only** (`T001..T050`) |

---

## 3. Project 1 `sfe_v1` Import Verification

| File | Rows × Cols | Key | Notes |
|---|---:|---|---|
| `../Pharma-SFE-Territory-Optimization/exports/sfe_v1/territories.csv` | 50 × 2 | `territory_id` | `territory_id`, `region` (6 regions) |
| `../Pharma-SFE-Territory-Optimization/exports/sfe_v1/territory_period.csv` | 800 × 9 | `(territory_id, quarter_start)` | `2021-01-01 .. 2024-10-01` (16 quarters); `assigned_target` is 100% null (not fabricated); `as_of_date` = day before quarter start |
| `../Pharma-SFE-Territory-Optimization/exports/sfe_v1/manifest.json` | — | — | `schema_version = "sfe_v1"`, `seed = 42`, `currency = "USD"`, `is_synthetic = true`, `assigned_target_simulated = false` |

---

## 4. Field Provenance Dictionary

| Field | Provenance | Description |
|---|---|---|
| `territory_id`, `region` | Observed (Project 1 `sfe_v1` / Synthetic) | Consistent string IDs (`T001..T050`) and region groupings |
| `quarter_start`, `as_of_date` | Observed / Derived | ISO quarter-start dates; `as_of_date` marks planning input availability |
| `sales` | Observed (2023–2024 raw synthetic) / Simulated (2021–2022 backtest) | Quarterly territory sales in USD (realized sales available only after quarter close) |
| `assigned_target` | Null by default | Preserved null when unrecorded; never silently fabricated from future actuals |
| `market_potential`, `capacity_hours`, `planned_workload_hours`, `competition_index` | Observed from `sfe_v1` / Simulated | Comparable period/currency planning inputs |
| `lag_1_sales`, `trailing_4q_sales`, `trailing_8q_sales`, `yoy_growth`, `opportunity_gap` | Derived (point-in-time) | Strictly computed using only information available on or before `as_of_date` |
| `target_proposed`, `target_benchmark`, `target_proportional` | Derived | Manager-allocated quotas summing exactly to fixed `total_goal` |
| `forecast_mean`, `forecast_median`, `pi80_*`, `pi95_*`, `prob_achieve` | Derived (Model) | Posterior predictive summaries from hierarchical Bayesian / fallback model |
| `attainment_pct`, `target_difficulty`, `required_growth_pct`, `achieved` | Derived | Fairness & evaluation metrics with explicit missing-denominator reason codes |
