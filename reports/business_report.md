# QuotaPlan | Q4 2024 simulation

The model passed its convergence checks. The proposed plan still warrants review. Only **8 of 50 territories** met quota in this holdout quarter, and the model assigned 37 territories less than a 25% chance of meeting quota.

This run used the standalone synthetic panel with seed 42. It included 16 quarters across 50 territories. The model trained on 750 observations through Q3 2024 and held out Q4 sales. The [earlier Project 1 report](project1_historical_report.md) covers a different dataset.

## Forecast diagnostics

| Measure | Full run |
|---|---:|
| Chains | 4 |
| Tuning steps per chain | 1,500 |
| Retained draws per chain | 2,000 |
| Quantities checked | 114 |
| Maximum R-hat | 1.00141 |
| Minimum bulk effective sample size | 4,769.9 |
| Minimum tail effective sample size | 2,766.3 |
| Divergences | 0 |
| Tree depth limit hits | 0 |

The four chains produced 8,000 draws. Convergence measures how consistently the sampler explored the model. Forecast accuracy and the effects of quota choices require separate evaluation.

## Allocation and review

The national goal of **$3,670,444.34** was 5% above the prior quarter’s sales. The proposed allocation reconciled to the cent. It used 40% historical sales, 30% market potential, 20% growth opportunity and 10% capacity.

- Total sales reached **84.49%** of the national goal. Giving each territory equal weight yielded **83.22%** mean attainment.
- Regional means ranged from 67.88% in the Midwest to 103.36% in the Southeast, a gap of 35.48 percentage points.
- The model flagged 37 targets below 25% and four above 85% probability of success. Nine targets fell within the review range. These flags help prioritize investigation.

## Backtesting and decision

Over eight holdout quarters, the proposed allocation produced a wider spread of attainment than the rescaled historical benchmark. The standard deviation was 22.47 percentage points for the proposed plan and 12.69 for the benchmark. The corresponding gaps between regional means were 29.38 and 5.20 percentage points.

Compare the historical benchmark and the historical-heavy preset before adopting the proposed weights. The simulation holds sales fixed and cannot measure how a change in incentives would affect future sales.

[Run summary](run_summary.json) · [Territory forecasts](territory_recommendations.csv) · [Regional results](fairness_region_summary.csv) · [Quota comparison](backtest_quota_comparison.csv) · [Baseline forecast accuracy](backtest_forecast_accuracy.csv)
