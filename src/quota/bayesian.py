"""Hierarchical Bayesian sales forecasting (PyMC + ArviZ) with zero-safe nonnegative likelihood.

- Partial pooling across regions and territories on log1p(sales) scale (back-transformed with expm1
  and clipped at 0 so draws are strictly nonnegative and handle zero-sales observations cleanly).
- Scalers fit strictly on training data (cutoff < evaluation quarter).
- Generates posterior predictive draws on original currency scale.
- Computes P(sales >= target) = fraction of posterior predictive draws at or above target.
- Reports forecast median, mean, 80% & 95% predictive intervals, R-hat, ESS, and divergences.
- Supports `smoke` (fast) and `full` sampling modes, plus honest unavailable status if PyMC fails.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import CACHE_DIR


def compute_probability_of_achievement(draws: np.ndarray, target: float) -> float:
    """Compute P(sales >= target) strictly as fraction of predictive draws >= target.

    Example: draws=[80, 100, 110, 120], target=100 -> 0.75.
    """
    arr = np.asarray(draws, dtype=float)
    if arr.size == 0 or not np.isfinite(target):
        return float("nan")
    return float(np.mean(arr >= float(target)))


def summarize_predictive_draws(draws: np.ndarray, target: Optional[float] = None) -> Dict[str, Any]:
    """Summarize posterior predictive draws with mean, median, 80% and 95% predictive intervals."""
    arr = np.asarray(draws, dtype=float)
    if arr.size == 0:
        return {
            "forecast_mean": None,
            "forecast_median": None,
            "pi80_low": None,
            "pi80_high": None,
            "pi95_low": None,
            "pi95_high": None,
            "prob_achieve": None,
        }
    p95_lo, p80_lo, med, p80_hi, p95_hi = np.percentile(arr, [2.5, 10.0, 50.0, 90.0, 97.5])
    out = {
        "forecast_mean": round(float(np.mean(arr)), 2),
        "forecast_median": round(float(med), 2),
        "pi80_low": round(float(p80_lo), 2),
        "pi80_high": round(float(p80_hi), 2),
        "pi95_low": round(float(p95_lo), 2),
        "pi95_high": round(float(p95_hi), 2),
    }
    out["prob_achieve"] = (
        round(compute_probability_of_achievement(arr, float(target)), 4)
        if target is not None and np.isfinite(target)
        else None
    )
    return out


# Increment when the likelihood, priors, sampler, or diagnostic criteria change.
MODEL_VERSION = "gaussian-marginal-v1"
SAMPLING = {
    "smoke": dict(chains=4, tune=1000, draws=1000, target_accept=0.95),
    "full": dict(chains=4, tune=1500, draws=2000, target_accept=0.97),
}
BETA_NAMES = ("mu_global", "beta_pot", "beta_cap", "beta_sin", "beta_cos")


def _prepare_panel(territories, territory_period):
    df = territory_period.merge(territories[["territory_id", "region"]], on="territory_id", how="left")
    df["_q_dt"] = pd.to_datetime(df["quarter_start"])
    df = df.sort_values(["territory_id", "_q_dt"]).reset_index(drop=True)
    return df


def forecast_key(territories, territory_period, quarter, mode="full", seed=42):
    """Identify an offline forecast with the same key as a live fit."""
    return _cache_key(_prepare_panel(territories, territory_period), territories, quarter, mode, seed)


def _cache_key(df, territories, cutoff_quarter, mode, seed):
    """Key on model inputs only. Holdout sales and future rows never enter the fit."""
    cut = pd.Timestamp(cutoff_quarter)
    inputs = df.loc[df["_q_dt"] <= cut, [
        "territory_id", "_q_dt", "sales", "market_potential", "capacity_hours"
    ]].copy()
    inputs["sales"] = inputs["sales"].astype(float).where(inputs["_q_dt"] < cut)
    digest = hashlib.sha256(f"{MODEL_VERSION}|{cut}|{mode}|{seed}|{SAMPLING[mode]}".encode())
    for frame in (inputs, territories[["territory_id", "region"]].sort_values("territory_id")):
        digest.update(pd.util.hash_pandas_object(frame, index=False).values.tobytes())
    return digest.hexdigest()[:24]


class _GaussianPanel:
    """Exact marginal likelihood for nested Normal intercepts on the log sales scale.

    Centering within territories separates independent noise contrasts from the
    territory means. Integrate the territory intercept into the variance of each
    mean, then apply the rank-one covariance update for each shared region effect.
    """

    def __init__(self, y, design, territory, region, n_regions):
        self.region = region
        self.membership = np.eye(n_regions)[region]
        self.count = np.bincount(territory, minlength=len(region)).astype(float)
        self.n = len(y)
        self.within_df = self.n - np.count_nonzero(self.count)
        data = np.column_stack((y, design))
        sums = np.zeros((len(region), data.shape[1]))
        np.add.at(sums, territory, data)
        self.means = sums / np.maximum(1, self.count[:, None])
        centered = data - self.means[territory]
        self.gram = centered.T @ centered

    def logp(self, beta, obs_var, terr_var, reg_var, xp=np):
        # Residual = [y, X] @ [1, -beta]. Both NumPy and PyTensor use this code.
        coeff = xp.concatenate([np.ones(1), -beta])
        means = xp.dot(self.means, coeff)
        within_ss = xp.dot(coeff, xp.dot(self.gram, coeff))
        denom = obs_var + self.count * terr_var
        precision = self.count / denom
        reg_scale = 1 + reg_var * xp.dot(self.membership.T, precision)
        score = xp.dot(self.membership.T, precision * means)
        quad = within_ss / obs_var + xp.sum(precision * means**2) - xp.sum(reg_var * score**2 / reg_scale)
        # Empty territories have no contribution to the determinant.
        logdet = self.within_df * xp.log(obs_var) + xp.sum(xp.log(denom[self.count > 0]))
        logdet += xp.sum(xp.log(reg_scale))
        return -0.5 * (self.n * np.log(2 * np.pi) + logdet + quad)

    def conditional_effects(self, post, rng):
        """Restore one joint region/territory draw for every hyperparameter draw."""
        beta = np.stack([post[k].values for k in BETA_NAMES], axis=-1)
        means = self.means[:, 0] - beta @ self.means[:, 1:].T
        obs, terr, reg = (post[k].values[..., None]**2 for k in ("sigma_obs", "sigma_terr", "sigma_reg"))
        denom = obs + self.count * terr
        precision = self.count / denom
        reg_var = reg / (1 + reg * (precision @ self.membership))
        reg_mean = reg_var * ((precision * means) @ self.membership)
        region = rng.normal(reg_mean, np.sqrt(reg_var))
        terr_mean = terr * precision * (means - region[..., self.region])
        territory = rng.normal(terr_mean, np.sqrt(terr * obs / denom))
        return region, territory


def _diagnostics(idata, az):
    """Use unrounded rank diagnostics for every coefficient and random effect."""
    summary = az.summary(idata, kind="diagnostics", round_to="none")
    max_rhat = float(summary.r_hat.to_numpy().max())
    bulk = float(summary.ess_bulk.to_numpy().min())
    tail = float(summary.ess_tail.to_numpy().min())
    divergences = int(idata.sample_stats["diverging"].sum().item())
    depth_hits = int(idata.sample_stats["reached_max_treedepth"].sum().item()) if "reached_max_treedepth" in idata.sample_stats else 0
    chains = int(idata.posterior.sizes["chain"])
    stable = bool(
        np.isfinite([max_rhat, bulk, tail]).all() and chains >= 4
        and max_rhat < 1.01 and min(bulk, tail) >= 400
        and divergences == 0 and depth_hits == 0
    )
    return {
        "status": "OK" if stable else "CONVERGENCE_WARNING",
        "chains": chains,
        "parameters_checked": len(summary),
        "max_rhat": round(max_rhat, 5) if np.isfinite(max_rhat) else None,
        "min_ess_bulk": round(bulk, 1) if np.isfinite(bulk) else None,
        "min_ess_tail": round(tail, 1) if np.isfinite(tail) else None,
        "divergences": divergences,
        "max_treedepth_hits": depth_hits,
        "stable": stable,
    }


def fit_hierarchical_bayesian_forecast(
    territories: pd.DataFrame,
    territory_period: pd.DataFrame,
    cutoff_quarter: str,
    mode: str = "full",  # "smoke" | "full"
    seed: int = 42,
    use_cache: bool = True,
    cache_dir: Path = CACHE_DIR,
    cache_only: bool = False,
) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
    """Fit hierarchical PyMC model on sales strictly BEFORE cutoff_quarter and draw predictive samples.

    Returns (draws_by_territory, diagnostics_dict).
    Never invents probabilities if PyMC is unavailable or fails.
    """
    cut_ts = pd.Timestamp(cutoff_quarter)
    df = _prepare_panel(territories, territory_period)

    train = df[df["_q_dt"] < cut_ts].copy()
    if train.empty:
        return {}, {"status": "UNAVAILABLE", "reason": "No training observations before cutoff_quarter"}

    cache_dir.mkdir(parents=True, exist_ok=True)
    ck = _cache_key(df, territories, cutoff_quarter, mode, seed)
    npz_path = cache_dir / f"bayes_{ck}.npz"
    meta_path = cache_dir / f"bayes_{ck}.json"

    if use_cache and npz_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["cache_hit"] = True
        with np.load(npz_path) as data:
            draws = {k: data[k] for k in data.files}
        return draws, meta

    if cache_only:
        return {}, {"status": "NOT_RUN", "cache_hit": False}

    # Browsing cached forecasts doesn't require initializing the sampler.
    try:
        import arviz as az
        import pymc as pm
    except Exception as exc:
        return {}, {
            "status": "UNAVAILABLE",
            "reason": f"Could not initialize PyMC or ArviZ ({type(exc).__name__}). Check the pinned dependencies.",
            "cache_hit": False,
        }

    # Build integer indices for regions & territories
    terr_list = sorted(territories["territory_id"].astype(str).unique().tolist())
    reg_list = sorted(territories["region"].astype(str).unique().tolist())
    t_to_idx = {t: i for i, t in enumerate(terr_list)}
    r_to_idx = {r: i for i, r in enumerate(reg_list)}
    terr_to_reg_idx = np.array(
        [r_to_idx[str(territories.set_index("territory_id").loc[t, "region"])] for t in terr_list],
        dtype=int,
    )

    # Fit scalers strictly on training data ONLY (zero leakage)
    y_train = np.log1p(np.maximum(0.0, pd.to_numeric(train["sales"], errors="coerce").fillna(0.0).to_numpy(dtype=float)))
    pot_tr = np.log1p(np.maximum(0.0, pd.to_numeric(train["market_potential"], errors="coerce").fillna(0.0).to_numpy(dtype=float)))
    cap_tr = np.log1p(np.maximum(0.0, pd.to_numeric(train["capacity_hours"], errors="coerce").fillna(0.0).to_numpy(dtype=float)))

    pot_mean, pot_std = float(pot_tr.mean()), float(pot_tr.std() or 1.0)
    cap_mean, cap_std = float(cap_tr.mean()), float(cap_tr.std() or 1.0)
    y_mean, y_std = float(y_train.mean()), float(y_train.std() or 1.0)

    x_pot = (pot_tr - pot_mean) / pot_std
    x_cap = (cap_tr - cap_mean) / cap_std
    # Simple seasonal sine/cosine feature
    q_num = train["_q_dt"].dt.quarter.to_numpy(dtype=float)
    x_sin = np.sin(2.0 * np.pi * q_num / 4.0)
    x_cos = np.cos(2.0 * np.pi * q_num / 4.0)

    obs_t_idx = train["territory_id"].astype(str).map(t_to_idx).to_numpy(dtype=int)

    # Prediction covariates for cutoff_quarter (use latest available if cutoff row not in frame)
    pred_rows = df[df["_q_dt"] == cut_ts]
    pred_map = pred_rows.set_index("territory_id").to_dict("index") if not pred_rows.empty else {}
    last_known = train.sort_values("_q_dt").groupby("territory_id").tail(1).set_index("territory_id").to_dict("index")

    xp_pot = np.zeros(len(terr_list), dtype=float)
    xp_cap = np.zeros(len(terr_list), dtype=float)
    cut_q = float(cut_ts.quarter)
    xp_sin = np.full(len(terr_list), np.sin(2.0 * np.pi * cut_q / 4.0))
    xp_cos = np.full(len(terr_list), np.cos(2.0 * np.pi * cut_q / 4.0))

    for i, tid in enumerate(terr_list):
        src = pred_map.get(tid) or last_known.get(tid) or {}
        pv = np.log1p(max(0.0, float(src.get("market_potential", 0.0) or 0.0)))
        cv = np.log1p(max(0.0, float(src.get("capacity_hours", 0.0) or 0.0)))
        xp_pot[i] = (pv - pot_mean) / pot_std
        xp_cap[i] = (cv - cap_mean) / cap_std

    settings = SAMPLING[mode]
    design = np.column_stack((np.ones_like(x_pot), x_pot, x_cap, x_sin, x_cos))
    pred_design = np.column_stack((np.ones_like(xp_pot), xp_pot, xp_cap, xp_sin, xp_cos))
    panel = _GaussianPanel(y_train, design, obs_t_idx, terr_to_reg_idx, len(reg_list))

    try:
        import pytensor.tensor as pt

        with pm.Model():
            # Same priors and likelihood as the explicit nested intercept model.
            beta = pt.stack([
                pm.Normal("mu_global", mu=y_mean, sigma=max(1.0, y_std)),
                pm.Normal("beta_pot", mu=0.5, sigma=1.0),
                pm.Normal("beta_cap", mu=0.2, sigma=0.8),
                pm.Normal("beta_sin", mu=0.0, sigma=0.5),
                pm.Normal("beta_cos", mu=0.0, sigma=0.5),
            ])
            sigma_reg = pm.HalfNormal("sigma_reg", sigma=1.0)
            sigma_terr = pm.HalfNormal("sigma_terr", sigma=1.0)
            sigma_obs = pm.HalfNormal("sigma_obs", sigma=max(0.5, y_std))
            pm.Potential("panel_logp", panel.logp(beta, sigma_obs**2, sigma_terr**2, sigma_reg**2, pt))
            idata = pm.sample(**settings, cores=1, random_seed=seed, progressbar=False)

        post = idata.posterior
        rng = np.random.default_rng(seed + 100)
        region, territory = panel.conditional_effects(post, rng)
        post["region_effect"] = (("chain", "draw", "region"), region)
        post["territory_effect"] = (("chain", "draw", "territory"), territory)
        beta_draws = np.stack([post[k].values for k in BETA_NAMES], axis=-1)
        mu = beta_draws @ pred_design.T + region[..., terr_to_reg_idx] + territory
        post["forecast_log_mean"] = (("chain", "draw", "territory"), mu)
        y_pred_log = rng.normal(mu, post["sigma_obs"].values[..., None])
        y_pred = np.expm1(np.clip(y_pred_log, 0.0, 20.0))
        draws_by_terr = {tid: np.round(y_pred[..., i].reshape(-1), 2) for i, tid in enumerate(terr_list)}
        diagnostics = {
            **_diagnostics(idata, az),
            "model": "hierarchical_pymc_log1p_normal",
            "model_version": MODEL_VERSION,
            "mode": mode,
            "seed": seed,
            "cutoff_quarter": cutoff_quarter,
            "n_train_rows": int(len(train)),
            "n_posterior_draws": int(post.sizes["chain"] * post.sizes["draw"]),
            "tune_per_chain": settings["tune"],
            "draws_per_chain": settings["draws"],
            "target_accept": settings["target_accept"],
            "cache_hit": False,
        }

        if use_cache:
            np.savez_compressed(npz_path, **draws_by_terr)
            meta_path.write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")

        return draws_by_terr, diagnostics

    except Exception as exc:
        return {}, {
            "status": "UNAVAILABLE",
            "reason": f"PyMC sampling failed ({type(exc).__name__}: {exc})",
            "cache_hit": False,
        }
