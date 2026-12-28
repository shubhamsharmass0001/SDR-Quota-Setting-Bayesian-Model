# Project 2 Business Report — Sales Target Setting, Bayesian Forecasting & Fairness Testing

> **Data Disclaimer:** Results below come from **Project 1's exported `sfe_v1` synthetic dataset** (`seed=42`, `50 territories × 16 quarters = 800 rows`, `2021-01-01 .. 2024-10-01`). All values are simulated portfolio results using pseudonymous IDs only (`T001..T050`). This is not an internal company framework.

---

## 1. Run Summary & Integration Check

| Parameter | Value |
|---|---|
| Data source mode | `sfe_v1_project1` (`../Pharma-SFE-Territory-Optimization/exports/sfe_v1`) |
| Schema validation | **PASS** — `50` territories, `800` territory-quarter rows, `16` quarters, `assigned_target` 100% null |
| Evaluation quarter | `2024-10-01` (derived goal strictly from prior quarter + 5% assumption) |
| Fixed total goal | **`\$1,736,143.75`** (`pre_round = \$1,736,143.75`, `post_round = \$1,736,143.75`, residual `\$0.00`) |
| Hierarchical Bayesian model | `hierarchical_pymc_log1p_normal` (`smoke`: 2 chains × 300 tune + 300 draws, `750` train rows) |
| Convergence diagnostics | `max_rhat = 1.01`, `min_ess_bulk = 332.0`, `divergences = 0`, `stable = true` |
| Review flags (`<25%` / `>85%`) | `40` `NORMAL`, **`10` `REVIEW_LOW_PROB`** *(corresponds to zero-rep / zero-sales territories)* |
| Automated tests | **11/11 PASSED** (`pytest -v`) |

---

## 2. Fairness Diagnostics (`2024-10-01`, `proposed_40_30_20_10`)

- **Overall:** mean attainment **`80.66%`**, std **`63.64%`**, achievement rate **`38.0%`**, max regional mean gap **`55.48 pp`**.
- **Omnibus tests (single cross-section, `n=50`):** One-way ANOVA `F=1.024` (`p=0.415`, `η²=0.104`); Kruskal-Wallis `H=7.984` (`p=0.157`). *(Non-significant results do **not** prove fairness.)*
- **Territory-clustered OLS (`R² = 0.7917`, `adj_R² = 0.7383`):**
  - `_z_lag_1_sales`: **`+49.56`** (`SE=15.24`, `p_FDR = 0.0063`) — statistically significant mechanical/structural association because low-sales/zero-rep territories receive non-zero targets from potential & opportunity-gap factors.
  - All regional indicators are **non-significant** after Benjamini-Hochberg FDR adjustment (`p_FDR >= 0.20`).
- **Engineered Fixture Sanity Checks** *(never evidence of real-world bias)*:
  - Known-bias fixture (`North` +25% target): `North` mean attainment = **`79.51%`**, max gap = **`31.80 pp`**.
  - Neutral control fixture: max gap = **`3.63 pp`**.

---

## 3. Rolling-Origin Backtest (`8` Training Qtrs → `8` Evaluated Qtrs `2023-01 .. 2024-10`)

### Forecast Accuracy *(Separate from Quota Fairness)*
| Model | Avg MAE (USD) | Avg WAPE (%) |
|---|---:|---:|
| Last-Quarter Naive | **\$15,800.89** | **43.55%** |
| Original Notebook Benchmark (60/40 ±35% cap) | \$20,872.79 | 57.75% |
| Seasonal-Naive (`t-4`) | \$41,858.55 | 116.35% |

*(Note: Early 2023 WAPE spiked ~192% due to the structural regime shift between Project 1's 2021–2022 simulated backtest history and its 2023–2024 raw synthetic data where 10 territories drop to zero reps/sales. By `2024-10-01`, MAE drops to **\$7,511.90** / `20.86%` WAPE for Last-Quarter Naive and **\$6,904.31** / `19.18%` for Seasonal-Naive.)*

### Quota Method Comparison *(Fixed-Sales Simulation)*
| Method | N | Mean Attain. | Std Attain. | Regional Gap | Achieve Rate | Median Req. Growth |
|---|---:|---:|---:|---:|---:|---:|
| `proportional_historical` | 360 | 81.09% | **52.26%** | **32.36 pp** | 32.8% | **6.13%** |
| `original_benchmark_rescaled` | 400 | 75.99% | 53.25% | 49.06 pp | **34.2%** | 6.33% |
| `proposed_40_30_20_10` | 400 | 75.00% | 69.43% | 52.74 pp | 28.2% | 22.48% |

---

## 4. Honest Limitations & Recommendation

1. **Zero-rep / zero-sales territories distort opportunity-weighted quotas:** The `10` zero-rep territories inherited from Project 1's raw dataset receive **all 10 `REVIEW_LOW_PROB` flags** when `market_potential` (30%) and `growth_opportunity` (20%) push positive targets onto zero-capacity territories.
2. **Proposed `40/30/20/10` is NOT automatically better than historical methods:** In our fixed-sales backtest, `proposed_40_30_20_10` had **higher** attainment dispersion (`69.43%` vs `53.25%`), **wider** regional gap (`52.74` vs `49.06 pp`), and **higher** median required growth (`22.48%` vs `6.33%`). Dropping the double-counted `growth_opportunity` factor (`no_growth_gap`) immediately lowers dispersion (`63.64% → 53.35%`) and required growth (`21.48% → 16.90%`).
3. **Fixed-sales simulation caveat:** Re-scoring historical sales against alternative quotas cannot predict how reps would have responded to different incentives.
4. **Recommendation:** **Do not deploy `40/30/20/10` blindly to unstaffed territories.** Exclude or cap zero-capacity territories first, prefer `no_growth_gap` (`50/37.5/0/12.5`) or `historical_heavy` (`70/15/10/5`) until staffing stabilizes, and run the PyMC model with `4 chains` (`full` mode) before formal planning sign-off.
