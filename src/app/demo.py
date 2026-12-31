"""Offline synthetic demo. Only custom calculations need the analytics libraries."""

import gzip
import json
from pathlib import Path

DEMO = Path(__file__).resolve().parent / "demo"
SNAPSHOT = DEMO / "reports.json.gz"
HISTORY = DEMO / "history.npz"


def read_reports():
    """Load public data only. No uploads, questions or custom plans are stored here."""
    with gzip.open(SNAPSHOT, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def _encode(draws):
    # All predictive values are rounded to cents by the model. Percentiles and
    # attainment probabilities depend on their distribution, not draw order.
    import numpy as np

    samples = np.stack([draws[k] for k in sorted(draws)])
    cents = np.rint(np.sort(samples, axis=1) * 100).astype(np.int64)
    return np.diff(cents, axis=1, prepend=0)


def _decode(deltas, ids):
    import numpy as np

    samples = np.cumsum(deltas, axis=1) / 100
    return dict(zip(sorted(ids), samples, strict=True))


def custom_plan(quarter, weights, goal, report):
    """Recalculate a visitor's quotas and probabilities without any sampling."""
    import numpy as np
    from src.app.planning import build_plan
    from src.quota.bayesian import forecast_key
    from src.quota.data_loader import generate_synthetic_panel

    ds = generate_synthetic_panel()
    diag = report["diagnostics"]
    key = forecast_key(ds.territories, ds.territory_period, quarter)
    if key != diag["input_key"]:
        raise ValueError("Forecast inputs changed. Rebuild the synthetic demo.")
    if quarter == "2024-10-01":
        # The original full forecast is already in the repo.
        with np.load(DEMO / f"bayes_{key}.npz", allow_pickle=False) as data:
            draws = dict(data)
    else:
        with np.load(HISTORY, allow_pickle=False) as data:
            draws = _decode(data[key], ds.territories.territory_id)
    return build_plan(ds, quarter, weights, goal, saved_forecast=(draws, diag))


def generate():
    """Run with python -m src.app.demo in the full local environment."""
    import numpy as np
    from src.app.planning import build_plan, load_panel
    from src.quota.bayesian import fit_hierarchical_bayesian_forecast, forecast_key
    from src.quota.config import CACHE_DIR
    from src.app.risk import generate_quarter

    ds, info = load_panel("synthetic")
    reports, history = {}, {}
    for quarter in info["quarters"][1:]:
        bundled = quarter == "2024-10-01"
        draws, diag = fit_hierarchical_bayesian_forecast(
            ds.territories, ds.territory_period, quarter, mode="full",
            cache_dir=DEMO if bundled else CACHE_DIR / "history", cache_only=bundled,
        )
        if not draws:
            raise RuntimeError(f"Missing forecast for {quarter}: {diag}")
        key = forecast_key(ds.territories, ds.territory_period, quarter)
        diag.update(input_key=key, bundled_demo=True, cache_hit=True)
        generate_quarter(key, draws)
        if not bundled:
            history[key] = _encode(draws)
            restored = _decode(history[key], ds.territories.territory_id)
            for tid, values in draws.items():
                np.testing.assert_array_equal(restored[tid], np.sort(values))
        _, reports[quarter] = build_plan(
            ds, quarter, info["presets"]["proposed_default"], saved_forecast=(draws, diag),
        )
        print(quarter, diag["status"], diag["max_rhat"])

    payload = json.dumps({"info": info, "reports": reports}, allow_nan=False, separators=(",", ":"))
    np.savez_compressed(HISTORY, **history)
    SNAPSHOT.write_bytes(gzip.compress(payload.encode(), mtime=0))


if __name__ == "__main__":
    generate()
