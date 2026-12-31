"""Compact joint predictive samples for the synthetic scenario workspace."""
import base64
import json
from pathlib import Path

from src.app import demo

OUTPUT = demo.DEMO / "joint"


def calibration(reports, cutoff):
    bins = [dict(count=0, predicted=0, hits=0, squared=0) for _ in range(5)]
    for quarter, report in reports.items():
        if quarter >= cutoff:
            continue
        for row in report["rows"]:
            p, hit = row["prob_achieve"], row["achieved"]
            if p is None or hit is None:
                continue
            group = bins[min(int(p * 5), 4)]
            group["count"] += 1
            group["predicted"] += p
            group["hits"] += hit
            group["squared"] += (p - hit) ** 2
    return bins


def samples(report):
    key = report["diagnostics"].get("input_key", "")
    path = OUTPUT / (key + ".json")
    return json.loads(path.read_text()) if path.is_file() else None


def generate_quarter(key, draws):
    import numpy as np

    ids = sorted(draws)
    # Same indices for every territory, every fourth draw from each of four chains.
    values = np.stack([draws[key][::4] for key in ids])
    cents = np.rint(values * 100)
    if values.shape != (len(ids), 2000) or not ((cents >= 0) & (cents < 2**32)).all():
        raise ValueError("Expected 8,000 joint draws with nonnegative sales in range")
    payload = dict(ids=ids, n=values.shape[1],
                   cents=base64.b64encode(cents.astype("<u4").tobytes()).decode())
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / (key + ".json")).write_text(json.dumps(payload, separators=(",", ":")))


if __name__ == "__main__":
    import numpy as np

    for report in demo.read_reports()["reports"].values():
        name = "bayes_" + report["diagnostics"]["input_key"] + ".npz"
        path = demo.DEMO / name
        with np.load(path if path.exists() else Path(".cache/history") / name) as data:
            generate_quarter(report["diagnostics"]["input_key"], data)
