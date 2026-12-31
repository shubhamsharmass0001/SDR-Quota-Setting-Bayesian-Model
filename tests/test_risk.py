"""Verify calibration timing and the joint simulation archive."""
import base64

import numpy as np

from src.app import demo, risk


def test_prior_periods_only():
    reports = demo.read_reports()["reports"]
    for i, quarter in enumerate(sorted(reports)):
        bins = risk.calibration(reports, quarter)
        assert sum(b["count"] for b in bins) == 50 * i
        assert all(0 <= b["squared"] <= b["count"] for b in bins)


def test_joint_samples():
    for report in demo.read_reports()["reports"].values():
        data = risk.samples(report)
        assert data["ids"] == sorted(row["territory_id"] for row in report["rows"])
        assert data["n"] == 2000
        draws = np.frombuffer(base64.b64decode(data["cents"]), dtype="<u4").reshape(50, 2000)
        for row in report["rows"]:
            values = draws[data["ids"].index(row["territory_id"])]
            assert abs((values >= round(row["target"] * 100)).mean() - row["prob_achieve"]) < .05
        if report["quarter"] == "2024-10-01":
            key = report["diagnostics"]["input_key"]
            with np.load(demo.DEMO / f"bayes_{key}.npz") as original:
                for i, tid in enumerate(data["ids"]):
                    np.testing.assert_array_equal(draws[i], np.rint(original[tid][::4] * 100))
