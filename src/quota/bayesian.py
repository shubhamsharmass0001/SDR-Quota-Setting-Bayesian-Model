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

try:
    import arviz as az
    import pymc as pm

    HAS_PYMC = True
except Exception:
    HAS_PYMC = False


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


def _cache_key(train_df: pd.DataFrame, cutoff_quarter: str, mode: str, seed: int) -> str:
    payload = f"{cutoff_quarter}|{mode}|{seed}|{len(train_df)}|{train_df['sales'].sum():.2f}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def fit_hierarchical_bayesian_forecast(
    territories: pd.DataFrame,
    territory_period: pd.DataFrame,
    cutoff_quarter: str,
    mode: str = "smoke",  # "smoke" | "full"
    seed: int = 42,
    use_cache: bool = True,
    cache_dir: Path = CACHE_DIR,
) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
    """Fit hierarchical PyMC model on sales strictly BEFORE cutoff_quarter and draw predictive samples.

    Returns (draws_by_territory, diagnostics_dict).
    Never invents probabilities if PyMC is unavailable or fails.
    """
    cut_ts = pd.Timestamp(cutoff_quarter)
    df = territory_period.merge(territories[["territory_id", "region"]], on="territory_id", how="left")
    df["_q_dt"] = pd.to_datetime(df["quarter_start"])
    df = df.sort_values(["territory_id", "_q_dt"]).reset_index(drop=True)

    train = df[df["_q_dt"] < cut_ts].copy()
    if train.empty:
        return {}, {"status": "UNAVAILABLE", "reason": "No training observations before cutoff_quarter"}

    cache_dir.mkdir(parents=True, exist_ok=True)
    ck = _cache_key(train, cutoff_quarter, mode, seed)
    npz_path = cache_dir / f"bayes_{ck}.npz"
    meta_path = cache_dir / f"bayes_{ck}.json"

    if use_cache and npz_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["cache_hit"] = True
        with np.load(npz_path) as data:
            draws = {k: data[k] for k in data.files}
        return draws, meta

    if not HAS_PYMC:
        return {}, {
            "status": "UNAVAILABLE",
            "reason": "PyMC/ArviZ not installed in active environment; historical benchmarks remain operational.",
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
    obs_r_idx = train["region"].astype(str).map(r_to_idx).to_numpy(dtype=int)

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

    draws_n = 300 if mode == "smoke" else 1000
    tune_n = 300 if mode == "smoke" else 800
    chains_n = 2

    try:
        with pm.Model():
            # Non-centered hierarchical intercept: Global -> Region -> Territory
            mu_global = pm.Normal("mu_global", mu=y_mean, sigma=max(1.0, y_std))
            sigma_reg = pm.HalfNormal("sigma_reg", sigma=1.0)
            z_reg = pm.Normal("z_reg", mu=0.0, sigma=1.0, shape=len(reg_list))
            mu_reg = mu_global + z_reg * sigma_reg

            sigma_terr = pm.HalfNormal("sigma_terr", sigma=1.0)
            z_terr = pm.Normal("z_terr", mu=0.0, sigma=1.0, shape=len(terr_list))
            alpha_terr = mu_reg[terr_to_reg_idx] + z_terr * sigma_terr

            beta_pot = pm.Normal("beta_pot", mu=0.5, sigma=1.0)
            beta_cap = pm.Normal("beta_cap", mu=0.2, sigma=0.8)
            beta_sin = pm.Normal("beta_sin", mu=0.0, sigma=0.5)
            beta_cos = pm.Normal("beta_cos", mu=0.0, sigma=0.5)

            sigma_obs = pm.HalfNormal("sigma_obs", sigma=max(0.5, y_std))

            mu_obs = (
                alpha_terr[obs_t_idx]
                + beta_pot * x_pot
                + beta_cap * x_cap
                + beta_sin * x_sin
                + beta_cos * x_cos
            )
            pm.Normal("y_obs", mu=mu_obs, sigma=sigma_obs, observed=y_train)

            idata = pm.sample(
                draws=draws_n,
                tune=tune_n,
                chains=chains_n,
                random_seed=seed,
                progressbar=False,
                target_accept=0.90,
            )

        # Diagnostics
        summary = az.summary(
            idata,
            var_names=["mu_global", "sigma_reg", "sigma_terr", "beta_pot", "beta_cap", "sigma_obs"],
        )
        max_rhat = float(summary["r_hat"].max()) if "r_hat" in summary.columns else float("nan")
        min_ess = float(summary["ess_bulk"].min()) if "ess_bulk" in summary.columns else float("nan")
        divergences = int(idata.sample_stats["diverging"].sum().item()) if "diverging" in idata.sample_stats else 0

        # Generate posterior predictive draws on original currency scale using exact posterior parameters
        post = idata.posterior
        rng = np.random.default_rng(seed + 100)
        mu_g_s = post["mu_global"].values.reshape(-1)
        sig_r_s = post["sigma_reg"].values.reshape(-1)
        zr_s = post["z_reg"].values.reshape(-1, len(reg_list))
        sig_t_s = post["sigma_terr"].values.reshape(-1)
        zt_s = post["z_terr"].values.reshape(-1, len(terr_list))
        bp_s = post["beta_pot"].values.reshape(-1)
        bc_s = post["beta_cap"].values.reshape(-1)
        bsin_s = post["beta_sin"].values.reshape(-1)
        bcos_s = post["beta_cos"].values.reshape(-1)
        sobs_s = post["sigma_obs"].values.reshape(-1)

        n_s = len(mu_g_s)
        draws_by_terr: Dict[str, np.ndarray] = {}
        for i, tid in enumerate(terr_list):
            r_idx = terr_to_reg_idx[i]
            alpha_s = mu_g_s + zr_s[:, r_idx] * sig_r_s + zt_s[:, i] * sig_t_s
            mu_pred_log = alpha_s + bp_s * xp_pot[i] + bc_s * xp_cap[i] + bsin_s * xp_sin[i] + bcos_s * xp_cos[i]
            y_pred_log = rng.normal(mu_pred_log, sobs_s)
            # Clip extreme log tails defensively before expm1
            y_pred_log = np.clip(y_pred_log, 0.0, 20.0)
            y_pred_cur = np.maximum(0.0, np.expm1(y_pred_log))
            draws_by_terr[tid] = np.round(y_pred_cur, 2)

        stable = bool((np.isfinite(max_rhat) and max_rhat < 1.05) and divergences == 0)
        diagnostics = {
            "status": "OK" if stable else "CONVERGENCE_WARNING",
            "model": "hierarchical_pymc_log1p_normal",
            "mode": mode,
            "seed": seed,
            "cutoff_quarter": cutoff_quarter,
            "n_train_rows": int(len(train)),
            "n_posterior_draws": int(n_s),
            "max_rhat": round(max_rhat, 4) if np.isfinite(max_rhat) else None,
            "min_ess_bulk": round(min_ess, 1) if np.isfinite(min_ess) else None,
            "divergences": divergences,
            "stable": stable,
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
