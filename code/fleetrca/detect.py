"""Phase 2b: anomaly detection against the fleet and against each cell's own cohort.

Two robust scores per metric (bad direction only, higher = worse):
  fleet_z = 0.6745 * (x - median_fleet) / MAD_fleet
  peer_z  = 0.6745 * (x - median_of_other_cells_in_group) / MAD_pooled_residuals
The pooled residual MAD is used because one group has only 4 cells and a MAD of 3 numbers
is meaningless. Robust statistics matter because the outlier we hunt would inflate a
mean/std baseline and hide itself.

Classification:
  cohort pattern  : fleet-flagged and >= COHORT_SHARE_FOR_PATTERN of its group is fleet-flagged
  one-off (peer)  : peer-flagged (deviates from its own cohort)
  one-off (fleet) : fleet-flagged but its cohort is not
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

# metric -> (column, human label, unit). All oriented so that HIGHER = WORSE.
METRICS = {
    "capacity_loss": ("loss_pct_at_ref_efc", "Capacity loss at 200 EFC", "%"),
    "resistance_growth": ("r_growth_pct_at_ref_efc", "Pulse-resistance growth at 200 EFC", "%"),
    "thermal": ("dT_per_A2", "Temperature rise per A^2 under load", "degC/A^2"),
}
THERMAL_MIN_VALID = 0.95   # thermal metric only trusted if >=95% of temperature samples are valid


def robust_z(x: pd.Series, center: float | None = None, mad: float | None = None) -> pd.Series:
    x = x.astype(float)
    med = np.nanmedian(x) if center is None else center
    m = np.nanmedian(np.abs(x - med)) if mad is None else mad
    if not np.isfinite(m) or m == 0:
        return pd.Series(np.zeros(len(x)), index=x.index)
    return 0.6745 * (x - med) / m


def peer_residuals(df: pd.DataFrame, col: str) -> pd.Series:
    """x - median(other cells in the same group)."""
    out = pd.Series(np.nan, index=df.index)
    for _, g in df.groupby("part"):
        for i in g.index:
            others = g.loc[g.index != i, col].dropna()
            if len(others) >= 2 and pd.notna(df.at[i, col]):
                out.at[i] = df.at[i, col] - others.median()
    return out


# Low side also matters for these: resistance FALLING with age, or a cell that barely warms
# under load, is physically unexpected and usually points at the measurement, not the cell.
LOW_SIDE_METRICS = {"resistance_growth", "thermal"}


def score(cs: pd.DataFrame, threshold: float = C.ROBUST_Z_THRESHOLD,
          watch: float = C.WATCH_Z_THRESHOLD) -> pd.DataFrame:
    """Long table: one row per (cell, metric) with fleet_z, peer_z, level, side and pattern."""
    df = cs.copy()
    df.loc[df["temp_valid_frac"] < THERMAL_MIN_VALID, "dT_per_A2"] = np.nan
    rows = []
    for key, (col, label, unit) in METRICS.items():
        x = df[col]
        fz = robust_z(x)
        res = peer_residuals(df, col)
        mad_res = np.nanmedian(np.abs(res - np.nanmedian(res)))
        pz = robust_z(res, center=0.0, mad=mad_res)
        fleet_alert = fz >= threshold
        share_alert = fleet_alert.groupby(df["part"]).transform("mean")
        fleet_watch = fz >= watch
        share_watch = fleet_watch.groupby(df["part"]).transform("mean")
        for i in df.index:
            zs = [z for z in (fz.at[i], pz.at[i]) if pd.notna(z)] or [0.0]
            hi, lo = max(zs), min(zs)
            side, z = "high", hi
            if key in LOW_SIDE_METRICS and -lo > hi:
                side, z = "low", -lo
            if pd.isna(x.at[i]):
                level, pattern = "n/a", "not evaluated (invalid data)"
            else:
                level = "alert" if z >= threshold else ("watch" if z >= watch else "normal")
                if level == "normal":
                    pattern = "normal"
                elif side == "high" and (
                        (level == "alert" and fleet_alert.at[i] and share_alert.at[i] >= C.COHORT_SHARE_FOR_PATTERN)
                        or (level == "watch" and fleet_watch.at[i] and share_watch.at[i] >= C.COHORT_SHARE_FOR_PATTERN)):
                    pattern = "cohort pattern"
                elif (pz.at[i] if side == "high" else -pz.at[i]) >= (threshold if level == "alert" else watch):
                    pattern = "one-off (vs own cohort)"
                else:
                    pattern = "one-off (vs fleet)"
            rows.append(dict(cell=df.at[i, "cell"], part=df.at[i, "part"], metric=key, label=label, unit=unit,
                             value=x.at[i], fleet_median=np.nanmedian(x),
                             cohort_median_others=(x.at[i] - res.at[i]) if pd.notna(res.at[i]) else np.nan,
                             fleet_z=fz.at[i], peer_z=pz.at[i], side=side, z_used=z, level=level,
                             flagged=level == "alert", pattern=pattern))
    return pd.DataFrame(rows)


def data_quality_flags(dq: pd.DataFrame, cs: pd.DataFrame) -> pd.DataFrame:
    """Instrumentation / logging findings (these are anomalies too, just not in the cell)."""
    d = dq.merge(cs[["cell", "ref_found_by_signature_not_comment"]], on="cell", how="left")
    rows = []
    for _, r in d.iterrows():
        if r["temp_sentinel_frac"] > 0:
            rows.append(dict(cell=r["cell"], part=r["part"], issue="temperature sentinel / dropout",
                             value=r["temp_sentinel_frac"], detail=f"{int(r['temp_sentinel_samples']):,} samples "
                             f"({r['temp_sentinel_frac']:.1%}) outside {C.TEMP_VALID_RANGE_C} degC in "
                             f"{int(r['steps_with_temp_sentinel']):,} steps"))
        if r["comment_label_mismatch_steps"] > 0:
            rows.append(dict(cell=r["cell"], part=r["part"], issue="step label disagrees with measured current",
                             value=r["comment_label_mismatch_steps"], detail=f"{int(r['comment_label_mismatch_steps']):,} steps; "
                             f"{int(r['ref_found_by_signature_not_comment'] or 0)} reference discharges recovered by signature"))
    return pd.DataFrame(rows)


def isolation_forest(cs: pd.DataFrame, seed: int = 0) -> pd.DataFrame | None:
    """Optional multivariate cross-check (needs scikit-learn)."""
    try:
        from sklearn.ensemble import IsolationForest
    except ImportError:
        return None
    cols = [METRICS[k][0] for k in METRICS]
    d = cs[["cell", "part"] + cols].copy()
    d.loc[cs["temp_valid_frac"] < THERMAL_MIN_VALID, "dT_per_A2"] = np.nan
    d = d.dropna()
    X = (d[cols] - d[cols].median()) / (d[cols] - d[cols].median()).abs().median()
    m = IsolationForest(n_estimators=500, contamination=0.1, random_state=seed).fit(X)
    d["iforest_score"] = -m.score_samples(X)
    d["iforest_flag"] = m.predict(X) == -1
    return d[["cell", "part", "iforest_score", "iforest_flag"]].sort_values("iforest_score", ascending=False)


def injected_fault_validation(cs: pd.DataFrame, thresholds=(2.0, 2.5, 3.0, 3.5, 4.0),
                              magnitudes=None) -> pd.DataFrame:
    """SYNTHETIC validation: perturb ONE real cell's metric at a time and check whether the
    detector flags it. Real data has no fault labels, so this is the only recall estimate.
    Also reports how many REAL (unperturbed) cells are flagged at each threshold."""
    magnitudes = magnitudes or {"capacity_loss": 1.5, "resistance_growth": None, "thermal": 1.5}
    rows = []
    base = cs.copy()
    for thr in thresholds:
        real = score(base, thr)
        rows.append(dict(threshold=thr, fault="none (real data)", injected_cells=0,
                         detected=int(real.groupby("cell")["flagged"].any().sum()), rate=np.nan))
        for key, mult in magnitudes.items():
            col = METRICS[key][0]
            hit = n = 0
            for i in base.index:
                if pd.isna(base.at[i, col]) or (key == "thermal" and base.at[i, "temp_valid_frac"] < THERMAL_MIN_VALID):
                    continue
                pert = base.copy()
                if key == "resistance_growth":
                    pert.at[i, col] = base.at[i, col] + 30.0          # +30 points of R growth (e.g. a loose joint)
                else:
                    pert.at[i, col] = base.at[i, col] * mult
                s = score(pert, thr)
                n += 1
                hit += bool(s[(s["cell"] == base.at[i, "cell"]) & (s["metric"] == key)]["flagged"].iloc[0])
            desc = {"capacity_loss": "capacity loss x1.5", "resistance_growth": "R growth +30 pts",
                    "thermal": "dT/A^2 x1.5"}[key]
            rows.append(dict(threshold=thr, fault=desc, injected_cells=n, detected=hit, rate=hit / n if n else np.nan))
    return pd.DataFrame(rows)


def run(out_dir: Path, threshold: float = C.ROBUST_Z_THRESHOLD) -> dict:
    out_dir = Path(out_dir)
    cs = pd.read_csv(out_dir / "cell_features.csv")
    dq = pd.read_csv(out_dir / "data_quality.csv")
    sc = score(cs, threshold)
    sc.to_csv(out_dir / "anomaly_scores.csv", index=False)
    dqf = data_quality_flags(dq, cs)
    dqf.to_csv(out_dir / "data_quality_findings.csv", index=False)
    iso = isolation_forest(cs)
    if iso is not None:
        iso.to_csv(out_dir / "iforest.csv", index=False)
    val = injected_fault_validation(cs)
    val.to_csv(out_dir / "injected_fault_validation.csv", index=False)
    return dict(scores=sc, dq_findings=dqf, iforest=iso, validation=val)
