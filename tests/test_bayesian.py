"""Check the integrated likelihood, conditional sampler, diagnostic gate, and cache."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from src.quota.bayesian import BETA_NAMES, _GaussianPanel, _cache_key, _diagnostics


@pytest.mark.parametrize("terr_var,reg_var", [(0.45, 0.6), (1e-10, 0.5), (0.45, 1e-10)])
def test_marginal_matches_joint_normal(terr_var, reg_var):
    # Unbalanced observations, two territories sharing a region and an unseen territory.
    territory = np.array([0, 0, 0, 1, 2, 2])
    region = np.array([0, 0, 1, 1])
    y = np.array([3, 2, 4, 1, 4, 5], dtype=float)
    x = np.column_stack((np.ones(len(y)), np.arange(len(y))))
    beta = np.array([2.0, 0.4])
    panel = _GaussianPanel(y, x, territory, region, 2)
    obs_var = 0.25
    covariance = (
        obs_var * np.eye(len(y))
        + terr_var * np.equal.outer(territory, territory)
        + reg_var * np.equal.outer(region[territory], region[territory])
    )
    resid = y - x @ beta
    direct = -0.5 * (len(y) * np.log(2 * np.pi) + np.linalg.slogdet(covariance)[1]
                     + resid @ np.linalg.solve(covariance, resid))
    assert panel.logp(beta, obs_var, terr_var, reg_var) == pytest.approx(direct, abs=1e-10)


def test_conditional_draws_match_joint_gaussian_posterior():
    territory = np.array([0, 0, 1, 2])
    region = np.array([0, 0, 1, 1])
    y = np.array([0.25, 1, -0.5, 2.0])
    panel = _GaussianPanel(y, np.zeros((len(y), len(BETA_NAMES))), territory, region, 2)
    incidence = np.column_stack((np.eye(2)[region[territory]], np.eye(4)[territory]))
    prior_precision = np.diag([1 / 0.6**2] * 2 + [1 / 0.7**2] * 4)
    cov = np.linalg.inv(prior_precision + incidence.T @ incidence / 0.5**2)
    mean = cov @ incidence.T @ y / 0.5**2
    values = dict.fromkeys(BETA_NAMES, 0.0)
    values.update(sigma_obs=0.5, sigma_reg=0.6, sigma_terr=0.7)
    post = {k: SimpleNamespace(values=np.full((4, 10000), v)) for k, v in values.items()}
    r, t = panel.conditional_effects(post, np.random.default_rng(42))
    joint = np.concatenate((r, t), axis=-1).reshape(-1, 6)
    np.testing.assert_allclose(joint.mean(axis=0), mean, atol=0.012)
    np.testing.assert_allclose(np.cov(joint.T), cov, atol=0.012)


def test_cache_uses_covariates_and_region_but_excludes_held_out_outcomes():
    q = "2024-04-01"
    territories = pd.DataFrame({"territory_id": ["A", "B"], "region": ["North", "West"]})
    df = pd.DataFrame({
        "territory_id": ["A", "B", "A", "A"],
        "_q_dt": pd.to_datetime(["2024-01-01", "2024-01-01", q, "2024-07-01"]),
        "sales": [1., 2., 3., 4.], "market_potential": [10] * 4, "capacity_hours": [1] * 4,
    })

    def key():
        return _cache_key(df, territories, q, "full", 42)

    original = key()
    df.loc[2:, "sales"] += 100
    df.loc[3, "capacity_hours"] += 1
    assert key() == original
    df.loc[2, "market_potential"] += 1
    changed = key()
    assert changed != original
    df.loc[:1, "sales"] = [2., 1.]
    assert key() != changed
    previous = key()
    territories.loc[0, "region"] = "South"
    assert key() != previous


@pytest.mark.parametrize("rhat,bulk,tail,divergences,ok", [
    (1.001, 700, 600, 0, True), (1.0101, 700, 600, 0, False),
    (1.001, 399, 600, 0, False), (1.001, 700, 399, 0, False),
    (1.001, 700, 600, 1, False), (np.nan, 700, 600, 0, False),
])
def test_diagnostic_gate(rhat, bulk, tail, divergences, ok):
    summary = pd.DataFrame({"r_hat": [1.0, rhat], "ess_bulk": [700, bulk], "ess_tail": [600, tail]})
    az = SimpleNamespace(summary=lambda *args, **kwargs: summary)
    data = SimpleNamespace(posterior=SimpleNamespace(sizes={"chain": 4}),
                           sample_stats={"diverging": np.array([divergences])})
    assert _diagnostics(data, az)["stable"] is ok
