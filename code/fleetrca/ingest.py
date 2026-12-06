"""Phase 1: ingest NASA Randomized Battery Usage .mat files into tidy per-step tables.

One cell is parsed at a time and every step is reduced to summary numbers
(the same pattern you would use at fleet scale: never hold all raw samples).
Outputs (in <out>/):
  steps/<cell>.csv.gz      one row per step, charge-positive current, masked temperature
  ref_curves.csv.gz        raw samples of reference discharges only (for plots)
  data_quality.csv         one row per cell
"""
from __future__ import annotations

import argparse
import glob
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from . import quality as Q

try:
    _trapz = np.trapezoid
except AttributeError:  # numpy < 2
    _trapz = np.trapz


def find_mat_files(data_dir: Path) -> dict[str, Path]:
    """Map cell id -> .mat path under <data_dir>/unzipped/<part folder>/data/Matlab/."""
    out = {}
    for p in glob.glob(str(Path(data_dir) / "unzipped" / "*" / "data" / "Matlab" / "*.mat")):
        out[Path(p).stem] = Path(p)
    return dict(sorted(out.items(), key=lambda kv: int(kv[0][2:])))


def load_steps(path: Path):
    import scipy.io as sio  # optional dependency, only needed here
    m = sio.loadmat(str(path), squeeze_me=True, struct_as_record=False)["data"]
    return m, np.atleast_1d(m.step)


def _arr(x) -> np.ndarray:
    return np.atleast_1d(np.asarray(x, dtype=float))


def step_record(step, idx: int) -> tuple[dict, dict | None]:
    """Reduce one step struct to a dict of summary values. Also returns raw samples
    for reference-discharge-like steps (for plotting)."""
    schema = Q.check_schema(step)
    t = _arr(step.time)
    rt = _arr(step.relativeTime)
    v = _arr(step.voltage)
    i_raw = _arr(step.current)
    temp_raw = _arr(step.temperature)
    n = int(min(t.size, rt.size, v.size, i_raw.size, temp_raw.size))
    t, rt, v, i_raw, temp_raw = t[:n], rt[:n], v[:n], i_raw[:n], temp_raw[:n]
    i = Q.normalize_current(i_raw)
    temp, n_temp_masked = Q.mask_temperature(temp_raw)
    dt = np.diff(rt) if n > 1 else np.array([])
    dt_med = float(np.median(dt)) if dt.size else np.nan
    n_nonmono = int((dt <= 0).sum()) if dt.size else 0
    n_gaps = int((dt > C.GAP_FACTOR * dt_med).sum()) if dt.size and dt_med > 0 else 0
    vlo, vhi = C.VOLT_VALID_RANGE_V
    ok_t = np.isfinite(temp)
    i_mean = float(i.mean()) if n else np.nan
    kind = Q.measured_kind(i_mean)
    typ = str(step.type).strip()
    rec = dict(
        step_idx=idx,
        comment=str(step.comment).strip(),
        type=typ,
        kind=kind,
        type_mismatch=bool(n >= 3 and typ in ("C", "D", "R") and typ != kind),
        comment_mismatch=bool(n >= 3 and Q.comment_kind(str(step.comment)) not in ("?", kind)),
        date=str(step.date),
        n=n,
        schema_problems=";".join(schema),
        t_start=float(t[0]) if n else np.nan,
        t_end=float(t[-1]) if n else np.nan,
        duration_s=float(rt[-1] - rt[0]) if n else 0.0,
        dt_med=dt_med,
        i_mean_raw=float(i_raw.mean()) if n else np.nan,
        i_mean=i_mean,
        i_first=float(i[0]) if n else np.nan,
        i_rms=float(np.sqrt(np.mean(i ** 2))) if n else np.nan,
        i2_mean=float(np.mean(i ** 2)) if n else np.nan,
        v_first=float(v[0]) if n else np.nan,
        v_last=float(v[-1]) if n else np.nan,
        v_min=float(v.min()) if n else np.nan,
        v_max=float(v.max()) if n else np.nan,
        temp_first=float(temp[ok_t][0]) if ok_t.any() else np.nan,
        temp_last=float(temp[ok_t][-1]) if ok_t.any() else np.nan,
        temp_mean=float(np.nanmean(temp)) if ok_t.any() else np.nan,
        temp_max=float(np.nanmax(temp)) if ok_t.any() else np.nan,
        temp_valid_frac=float(ok_t.mean()) if n else np.nan,
        ah=float(_trapz(i, rt) / 3600.0) if n > 1 else 0.0,       # signed, charge-positive
        wh=float(_trapz(i * v, rt) / 3600.0) if n > 1 else 0.0,
        n_temp_masked=n_temp_masked,
        n_v_oor=int(((v < vlo) | (v > vhi)).sum()),
        n_i_oor=int((np.abs(i) > C.CURRENT_ABS_MAX_A).sum()),
        n_nonmono=n_nonmono,
        n_gaps=n_gaps,
    )
    curve = None
    if kind == "D" and abs(abs(i_mean) - C.REF_DISCHARGE_CURRENT_A) < C.REF_CURRENT_TOL_A \
            and rec["duration_s"] >= C.REF_MIN_DURATION_S:
        curve = dict(rt=rt, v=v, i=i, temp=temp)
    return rec, curve


def ingest_cell(cell: str, path: Path, out_dir: Path) -> dict:
    """Parse one cell, write its step table, return its quality summary row."""
    part = C.CELL_TO_PART[cell]
    meta, steps = load_steps(path)
    recs, curves = [], []
    for k, s in enumerate(steps):
        rec, curve = step_record(s, k)
        recs.append(rec)
        if curve is not None:
            df = pd.DataFrame(curve)
            df.insert(0, "step_idx", k)
            curves.append(df)
    df = pd.DataFrame(recs)
    df.insert(0, "cell", cell)
    df.insert(1, "part", part)
    df["gap_before_s"] = (df["t_start"] - df["t_end"].shift(1)).fillna(0.0)
    steps_dir = Path(out_dir) / "steps"
    steps_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(steps_dir / f"{cell}.csv.gz", index=False)
    if curves:
        cdf = pd.concat(curves, ignore_index=True)
        cdf.insert(0, "cell", cell)
        cdf.to_csv(steps_dir / f"{cell}_refcurves.csv.gz", index=False)
    q = Q.cell_quality_summary(df)
    q.update(cell=cell, part=part, procedure=str(getattr(meta, "procedure", "")))
    return q


def _worker(args):
    cell, path, out_dir = args
    return ingest_cell(cell, Path(path), Path(out_dir))


def run(data_dir: Path, out_dir: Path, cells: list[str] | None = None, workers: int = 3) -> pd.DataFrame:
    files = find_mat_files(data_dir)
    if not files:
        raise FileNotFoundError(f"No .mat files under {data_dir}/unzipped. Run the download step first.")
    if cells:
        files = {c: p for c, p in files.items() if c in cells}
    jobs = [(c, str(p), str(out_dir)) for c, p in files.items()]
    rows = []
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for q in ex.map(_worker, jobs):
                print(f"  ingested {q['cell']:5s} steps={q['n_steps']:7d} samples={q['n_samples']:9d} "
                      f"temp_masked={q['temp_sentinel_frac']:.1%} comment_mismatch={q['comment_label_mismatch_steps']}", flush=True)
                rows.append(q)
    else:
        for j in jobs:
            q = _worker(j)
            print(f"  ingested {q['cell']}", flush=True)
            rows.append(q)
    dq = pd.DataFrame(rows)
    cols = ["cell", "part"] + [c for c in dq.columns if c not in ("cell", "part")]
    dq = dq[cols].sort_values("cell", key=lambda s: s.str[2:].astype(int))
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    dq.to_csv(Path(out_dir) / "data_quality.csv", index=False)
    return dq


def load_all_steps(out_dir: Path, cells: list[str] | None = None) -> pd.DataFrame:
    paths = sorted(glob.glob(str(Path(out_dir) / "steps" / "RW*.csv.gz")))
    paths = [p for p in paths if not p.endswith("_refcurves.csv.gz")]
    dfs = []
    for p in paths:
        cell = Path(p).name.split(".")[0]
        if cells and cell not in cells:
            continue
        dfs.append(pd.read_csv(p, low_memory=False))
    if not dfs:
        raise FileNotFoundError(f"No step tables in {out_dir}/steps. Run ingest first.")
    return pd.concat(dfs, ignore_index=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(C.DEFAULT_DATA_DIR))
    ap.add_argument("--out", default=str(C.DEFAULT_OUT_DIR))
    a = ap.parse_args()
    print(run(Path(a.data_dir), Path(a.out)))
