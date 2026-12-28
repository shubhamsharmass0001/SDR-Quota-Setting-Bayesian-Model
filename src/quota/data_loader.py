"""sfe_v1 loader (Project 1 integration), standalone synthetic demo, bias/neutral fixtures, and CSV/XLSX importer."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd

from .config import PROJECT1_SFE_V1_DIR, QuotaConfig

try:
    from rapidfuzz import fuzz

    HAS_RAPIDFUZZ = True
except ImportError:
    import difflib

    HAS_RAPIDFUZZ = False


REQUIRED_TERRITORIES_COLS = ["territory_id", "region"]
REQUIRED_PERIOD_COLS = [
    "territory_id",
    "quarter_start",
    "sales",
    "assigned_target",
    "market_potential",
    "capacity_hours",
    "planned_workload_hours",
    "competition_index",
    "as_of_date",
]


@dataclass
class LoadedDataset:
    territories: pd.DataFrame
    territory_period: pd.DataFrame
    manifest: Dict[str, Any] = field(default_factory=dict)
    source_mode: str = "synthetic"

    def to_duckdb(self) -> duckdb.DuckDBPyConnection:
        con = duckdb.connect()
        con.register("__terr", self.territories)
        con.execute("CREATE OR REPLACE TABLE territories AS SELECT * FROM __terr")
        con.unregister("__terr")
        con.register("__tp", self.territory_period)
        con.execute("CREATE OR REPLACE TABLE territory_period AS SELECT * FROM __tp")
        con.unregister("__tp")
        con.execute(
            """
            CREATE OR REPLACE VIEW v_territory_quarter_panel AS
            SELECT
                tp.*,
                t.region
            FROM territory_period tp
            JOIN territories t USING (territory_id);
            """
        )
        con.execute(
            """
            CREATE OR REPLACE VIEW v_sales_reconciliation AS
            SELECT
                quarter_start,
                COUNT(*) AS territory_rows,
                COUNT(DISTINCT territory_id) AS distinct_territories,
                SUM(sales) AS total_sales,
                SUM(COALESCE(assigned_target, 0.0)) AS total_assigned_target
            FROM territory_period
            GROUP BY quarter_start
            ORDER BY quarter_start;
            """
        )
        return con


def validate_sfe_v1(territories: pd.DataFrame, territory_period: pd.DataFrame) -> Dict[str, Any]:
    """Validate sfe_v1 schema, PK uniqueness, FK integrity, ISO quarter-start dates, and numeric ranges."""
    errors: List[str] = []
    for c in REQUIRED_TERRITORIES_COLS:
        if c not in territories.columns:
            errors.append(f"territories.csv missing column '{c}'")
    for c in REQUIRED_PERIOD_COLS:
        if c not in territory_period.columns:
            errors.append(f"territory_period.csv missing column '{c}'")
    if errors:
        return {"valid": False, "errors": errors}

    if territories["territory_id"].duplicated().any():
        errors.append("Duplicate territory_id in territories.csv")
    if territory_period.duplicated(subset=["territory_id", "quarter_start"]).any():
        errors.append("Duplicate (territory_id, quarter_start) in territory_period.csv")

    orphans = set(territory_period["territory_id"].astype(str)) - set(territories["territory_id"].astype(str))
    if orphans:
        errors.append(f"Orphan territory_id values: {sorted(orphans)[:5]}")

    q_dt = pd.to_datetime(territory_period["quarter_start"], errors="coerce")
    if q_dt.isna().any() or not ((q_dt.dt.day == 1) & q_dt.dt.month.isin([1, 4, 7, 10])).all():
        errors.append("quarter_start must contain valid ISO quarter-start dates")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "territories_rows": int(len(territories)),
        "period_rows": int(len(territory_period)),
        "n_quarters": int(territory_period["quarter_start"].nunique()),
        "assigned_target_null_pct": round(float(territory_period["assigned_target"].isna().mean() * 100.0), 2),
    }


def load_sfe_v1(sfe_v1_dir: Path = PROJECT1_SFE_V1_DIR) -> LoadedDataset:
    """Import and validate Project 1's exported sfe_v1 dataset."""
    terr_path = sfe_v1_dir / "territories.csv"
    tp_path = sfe_v1_dir / "territory_period.csv"
    man_path = sfe_v1_dir / "manifest.json"
    if not terr_path.exists() or not tp_path.exists():
        raise FileNotFoundError(f"sfe_v1 files not found in {sfe_v1_dir}")

    terr = pd.read_csv(terr_path)
    tp = pd.read_csv(tp_path)
    terr["territory_id"] = terr["territory_id"].astype(str)
    tp["territory_id"] = tp["territory_id"].astype(str)
    tp["quarter_start"] = pd.to_datetime(tp["quarter_start"]).dt.strftime("%Y-%m-%d")
    tp["as_of_date"] = pd.to_datetime(tp["as_of_date"]).dt.strftime("%Y-%m-%d")

    val = validate_sfe_v1(terr, tp)
    if not val["valid"]:
        raise ValueError(f"Invalid sfe_v1 dataset: {val['errors']}")

    manifest = json.loads(man_path.read_text(encoding="utf-8")) if man_path.exists() else {}
    manifest["import_validation"] = val
    manifest["imported_from"] = str(sfe_v1_dir)
    return LoadedDataset(territories=terr, territory_period=tp, manifest=manifest, source_mode="sfe_v1_project1")


def generate_synthetic_panel(config: Optional[QuotaConfig] = None) -> LoadedDataset:
    """Standalone deterministic 50-territory x 16-quarter synthetic demo (no Project 1 needed)."""
    cfg = config or QuotaConfig()
    rng = np.random.default_rng(cfg.seed)
    regions = ["Northeast", "Southeast", "Midwest", "Southwest", "West", "Northwest"]
    reg_growth = {"Northeast": 0.02, "Southeast": 0.035, "Midwest": 0.01, "Southwest": 0.03, "West": 0.025, "Northwest": 0.015}

    terr_ids = [f"T{i:03d}" for i in range(1, cfg.n_territories + 1)]
    terr_regs = [regions[i % len(regions)] for i in range(cfg.n_territories)]
    territories = pd.DataFrame({"territory_id": terr_ids, "region": terr_regs})

    quarters = pd.date_range(cfg.start_quarter, periods=cfg.n_quarters, freq="QS")
    rows = []
    for i, tid in enumerate(terr_ids):
        reg = terr_regs[i]
        base_pot = float(rng.uniform(45000.0, 210000.0))
        comp = float(np.round(rng.uniform(0.25, 0.85), 3))
        cap = float(np.round(rng.uniform(280.0, 760.0), 2))
        wl = float(np.round(cap * rng.uniform(0.15, 0.85), 2))
        base_sales = base_pot * rng.uniform(0.28, 0.62) * (1.0 - 0.25 * comp)
        for q_idx, q_dt in enumerate(quarters):
            seasonal = 1.0 + 0.08 * np.sin(2.0 * np.pi * (q_idx % 4) / 4.0)
            trend = (1.0 + reg_growth[reg]) ** q_idx
            noise = float(rng.normal(1.0, 0.08))
            sales = round(max(0.0, base_sales * seasonal * trend * noise), 2)
            rows.append(
                {
                    "territory_id": tid,
                    "quarter_start": q_dt.strftime("%Y-%m-%d"),
                    "sales": sales,
                    "assigned_target": pd.NA,
                    "market_potential": round(base_pot * (1.0 + 0.01 * q_idx), 2),
                    "capacity_hours": cap,
                    "planned_workload_hours": wl,
                    "competition_index": comp,
                    "as_of_date": (q_dt - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                }
            )

    tp = pd.DataFrame(rows)
    manifest = {
        "schema_version": "sfe_v1",
        "seed": cfg.seed,
        "currency": cfg.currency,
        "is_synthetic": True,
        "assigned_target_simulated": False,
        "date_range": {
            "quarter_start_min": str(tp["quarter_start"].min()),
            "quarter_start_max": str(tp["quarter_start"].max()),
            "n_quarters": int(cfg.n_quarters),
        },
        "source": "standalone_synthetic_demo",
    }
    return LoadedDataset(territories=territories, territory_period=tp, manifest=manifest, source_mode="standalone_synthetic")


def load_active_dataset(
    mode: str = "auto",
    sfe_v1_dir: Path = PROJECT1_SFE_V1_DIR,
    config: Optional[QuotaConfig] = None,
) -> LoadedDataset:
    """Load Project 1 sfe_v1 when available (default 'auto'), else standalone synthetic demo."""
    if mode == "sfe_v1" or (mode == "auto" and (sfe_v1_dir / "territory_period.csv").exists()):
        return load_sfe_v1(sfe_v1_dir)
    return generate_synthetic_panel(config=config)


def make_bias_control_fixtures(seed: int = 42) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Generate separate (known_bias_df, neutral_control_df) test fixtures.

    NOTE: These engineered fixtures verify fairness-test sensitivity ONLY —
    they are NEVER used as evidence of real-world bias.
    """
    rng = np.random.default_rng(seed)
    regions = ["North", "South", "East", "West"]
    rows_bias = []
    rows_neutral = []
    for i in range(40):
        tid = f"F{i+1:03d}"
        reg = regions[i % 4]
        expected = 100000.0
        actual = float(expected * rng.normal(1.0, 0.03))
        # Known-bias fixture: North systematically gets +25% inflated targets
        target_b = expected * (1.25 if reg == "North" else 0.9167)
        target_n = expected
        common = {
            "territory_id": tid,
            "region": reg,
            "quarter_start": "2024-10-01",
            "actual_sales": round(actual, 2),
            "expected_sales": expected,
            "lag_1_sales": expected,
            "lag_growth_pct": 0.0,
            "market_potential": 200000.0,
            "competition_index": 0.5,
            "capacity_hours": 400.0,
        }
        rows_bias.append({**common, "target": round(target_b, 2)})
        rows_neutral.append({**common, "target": round(target_n, 2)})
    return pd.DataFrame(rows_bias), pd.DataFrame(rows_neutral)


# ── CSV / XLSX Importer with Explicit Aliases & Fuzzy Suggestions ─────────────
PERIOD_ALIASES: Dict[str, List[str]] = {
    "territory_id": ["terr_id", "territory", "territory_code", "brick_id"],
    "quarter_start": ["period_start", "quarter", "qtr_start", "date"],
    "sales": ["revenue", "actual_sales", "revenue_usd", "total_sales"],
    "assigned_target": ["target", "quota", "sales_target"],
    "market_potential": ["potential", "addressable_market"],
    "capacity_hours": ["available_hours", "field_capacity_hours"],
    "planned_workload_hours": ["workload_hours", "planned_hours"],
    "competition_index": ["competitor_intensity", "comp_index"],
    "as_of_date": ["snapshot_date", "available_date"],
}


def propose_period_mapping(df: pd.DataFrame, fuzzy_threshold: float = 65.0) -> Dict[str, Any]:
    alias_lookup = {a.lower(): k for k, vals in PERIOD_ALIASES.items() for a in vals}
    exact, alias_m, fuzzy_s, unmapped = {}, {}, [], []
    claimed = set()
    for col in df.columns:
        low = str(col).strip().lower()
        if low in REQUIRED_PERIOD_COLS:
            exact[col] = low
            claimed.add(low)
        elif low in alias_lookup and alias_lookup[low] not in claimed:
            alias_m[col] = alias_lookup[low]
            claimed.add(alias_lookup[low])
        else:
            unmapped.append(col)
    remaining = [c for c in REQUIRED_PERIOD_COLS if c not in claimed]
    for col in unmapped:
        best_c, best_s = None, 0.0
        for c in remaining:
            s = (
                float(fuzz.token_sort_ratio(str(col).lower(), c.lower()))
                if HAS_RAPIDFUZZ
                else difflib.SequenceMatcher(None, str(col).lower(), c.lower()).ratio() * 100.0
            )
            if s > best_s:
                best_s, best_c = s, c
        if best_c and best_s >= fuzzy_threshold:
            fuzzy_s.append({"source_column": col, "suggested_column": best_c, "score": round(best_s, 1)})
    missing = [c for c in ["territory_id", "quarter_start", "sales"] if c not in claimed]
    return {
        "exact_matches": exact,
        "alias_matches": alias_m,
        "fuzzy_suggestions": fuzzy_s,
        "missing_required": missing,
        "needs_confirmation": len(fuzzy_s) > 0,
    }


def validate_imported_period(
    df: pd.DataFrame,
    column_mapping: Dict[str, str],
) -> Dict[str, Any]:
    ren = df.rename(columns=column_mapping).copy()
    req = ["territory_id", "quarter_start", "sales"]
    miss = [c for c in req if c not in ren.columns]
    if miss:
        return {
            "accepted_df": pd.DataFrame(),
            "rejected_df": df.assign(_reject_reason=f"Missing required columns: {miss}"),
            "summary": {"input_rows": len(df), "accepted_rows": 0, "rejected_rows": len(df)},
        }
    reasons: List[List[str]] = [[] for _ in range(len(ren))]
    for c in req:
        bad = ren[c].isna() | (ren[c].astype(str).str.strip() == "")
        for pos in [ren.index.get_loc(i) for i in ren.index[bad]]:
            reasons[pos].append(f"Null required '{c}'")
    sales_num = pd.to_numeric(ren["sales"], errors="coerce")
    for pos in [ren.index.get_loc(i) for i in ren.index[sales_num.isna() | (sales_num < 0)]]:
        reasons[pos].append("Invalid or negative 'sales'")
    ren["sales"] = sales_num
    q_dt = pd.to_datetime(ren["quarter_start"], errors="coerce")
    for pos in [ren.index.get_loc(i) for i in ren.index[q_dt.isna()]]:
        reasons[pos].append("Invalid date in 'quarter_start'")
    ren["quarter_start"] = q_dt.dt.strftime("%Y-%m-%d")
    dups = ren.duplicated(subset=["territory_id", "quarter_start"], keep="first")
    for pos in [ren.index.get_loc(i) for i in ren.index[dups]]:
        reasons[pos].append("Duplicate (territory_id, quarter_start)")

    mask = [len(r) == 0 for r in reasons]
    acc = ren.loc[mask].copy().reset_index(drop=True)
    rej = ren.loc[[not m for m in mask]].copy()
    rej["_reject_reason"] = ["; ".join(r) for r, m in zip(reasons, mask) if not m]
    rej = rej.reset_index(drop=True)
    return {
        "accepted_df": acc,
        "rejected_df": rej,
        "summary": {"input_rows": int(len(df)), "accepted_rows": int(len(acc)), "rejected_rows": int(len(rej))},
    }
