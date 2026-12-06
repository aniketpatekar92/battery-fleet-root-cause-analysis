"""Phase 2a: per-checkpoint and per-cell health features from the step tables.

Every feature has a physical meaning:
  capacity (Ah)      coulomb count of each 1 A reference discharge (full 4.2 V -> 3.2 V)
  SOH                capacity / first reference capacity of the same cell
  throughput / EFC   cumulative discharge Ah (age axis), EFC = Ah / initial capacity
  R_pulse (mOhm)     instantaneous voltage drop at the start of the 1 A pulsed-load test
                     (dV/dI after a >=15 min rest): mostly ohmic + fast charge-transfer resistance
  dT per A^2         (load temperature - ambient estimate) / mean(I^2) during random-walk load.
                     Heat generation ~ I^2 R, so this is ~ R * thermal resistance to ambient.
  CE / RTE           coulombic and energy (round-trip) efficiency over each window
Reference tests are found by their measured SIGNATURE (1 A, >= 50 min, full discharge),
not only by the step comment, because some step comments are mislabeled in the raw data.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C


def _is_ref_discharge(s: pd.DataFrame) -> pd.Series:
    return ((s["kind"] == "D")
            & ((s["i_mean"].abs() - C.REF_DISCHARGE_CURRENT_A).abs() < C.REF_CURRENT_TOL_A)
            & (s["duration_s"] >= C.REF_MIN_DURATION_S)
            & (s["v_first"] > 4.0) & (s["v_min"] < 3.3))


def _is_pulse(s: pd.DataFrame) -> pd.Series:
    prev = s.shift(1)
    lo, hi = C.PULSE_DURATION_S
    return ((s["kind"] == "D")
            & ((s["i_mean"].abs() - C.PULSE_CURRENT_A).abs() < C.REF_CURRENT_TOL_A)
            & s["duration_s"].between(lo, hi)
            & (prev["kind"] == "R") & (prev["duration_s"] >= C.PULSE_PRE_REST_MIN_S))


def _is_rw_load(s: pd.DataFrame) -> pd.Series:
    return (s["kind"] == "D") & (s["i_mean"].abs() > 0.3) & (s["duration_s"].between(20, 400))


def cell_features(s: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Return (checkpoints table, pulse-resistance table, cell summary dict) for one cell."""
    s = s.sort_values("step_idx").reset_index(drop=True)
    cell, part = s["cell"].iloc[0], int(s["part"].iloc[0])
    dis_ah = (-s["ah"]).clip(lower=0)
    chg_ah = s["ah"].clip(lower=0)
    s["thru_ah_before"] = dis_ah.cumsum() - dis_ah
    s["dt"] = pd.to_datetime(s["date"], format="%d-%b-%Y %H:%M:%S", errors="coerce")
    t0 = s["dt"].min()

    ref = s[_is_ref_discharge(s)].copy()
    if ref.empty:
        return pd.DataFrame(), pd.DataFrame(), dict(cell=cell, part=part, n_checkpoints=0)
    ref["cap_ah"] = -ref["ah"]
    ref["energy_wh"] = -ref["wh"]
    cap0 = float(ref["cap_ah"].iloc[0])

    # ---- pulse resistance --------------------------------------------------------
    pul = s[_is_pulse(s)].copy()
    prev_v = s["v_last"].shift(1)
    pul["r_pulse_mohm"] = (prev_v.loc[pul.index] - pul["v_first"]) / pul["i_first"].abs() * 1000
    pul["pre_rest_v"] = prev_v.loc[pul.index]
    # a "train" = consecutive pulses (pulse, rest, pulse, ...) -> first pulse is at the highest SOC
    pul["train"] = (pul["step_idx"].diff().fillna(99) > 3).cumsum()
    trains = (pul.sort_values("step_idx").groupby("train")
              .agg(step_idx=("step_idx", "first"), thru_ah=("thru_ah_before", "first"),
                   r_first_mohm=("r_pulse_mohm", "first"), r_median_mohm=("r_pulse_mohm", "median"),
                   pre_rest_v=("pre_rest_v", "first"), n_pulses=("r_pulse_mohm", "size"))
              .reset_index(drop=True))
    trains = trains[(trains["r_first_mohm"] > 0) & (trains["r_first_mohm"] < 500)]
    trains.insert(0, "cell", cell)
    trains["efc"] = trains["thru_ah"] / cap0

    # ---- windows between checkpoints -----------------------------------------------------
    edges = list(ref["step_idx"]) + [int(s["step_idx"].max()) + 1]
    rows = []
    rests_long = s[(s["kind"] == "R") & (s["duration_s"] >= 1800) & s["temp_last"].notna()]
    amb_cell = float(rests_long["temp_last"].median()) if len(rests_long) else np.nan
    for k, (_, r) in enumerate(ref.iterrows()):
        lo = edges[k - 1] if k > 0 else 0
        w = s[(s["step_idx"] >= lo) & (s["step_idx"] < r["step_idx"])]
        load = w[_is_rw_load(w) & w["temp_mean"].notna()]
        rl = w[(w["kind"] == "R") & (w["duration_s"] >= 1800) & w["temp_last"].notna()]
        amb = float(rl["temp_last"].median()) if len(rl) else amb_cell
        if len(load):
            wt = load["duration_s"]
            load_t = float(np.average(load["temp_mean"], weights=wt))
            i2 = float(np.average(load["i2_mean"], weights=wt))
            i_rms = float(np.sqrt(i2))
        else:
            load_t = i2 = i_rms = np.nan
        d_ah, c_ah = float(dis_ah.loc[w.index].sum()), float(chg_ah.loc[w.index].sum())
        d_wh, c_wh = float((-w["wh"]).clip(lower=0).sum()), float(w["wh"].clip(lower=0).sum())
        rows.append(dict(
            cell=cell, part=part, k=k, step_idx=int(r["step_idx"]),
            ref_comment_ok=r["comment"] == "reference discharge",
            date=r["dt"], days=(r["dt"] - t0).total_seconds() / 86400 if pd.notna(r["dt"]) else np.nan,
            thru_ah=float(r["thru_ah_before"]), efc=float(r["thru_ah_before"]) / cap0,
            cap_ah=float(r["cap_ah"]), energy_wh=float(r["energy_wh"]), soh=float(r["cap_ah"]) / cap0,
            ref_temp_mean=r["temp_mean"],
            ambient_c=amb, load_temp_c=load_t, i_rms_load=i_rms,
            dT_per_A2=(load_t - amb) / i2 if (i2 and i2 > 0.05 and np.isfinite(load_t) and np.isfinite(amb)) else np.nan,
            temp_max_c=float(w["temp_max"].max()) if len(w) else np.nan,
            temp_valid_frac=float(np.average(w["temp_valid_frac"].fillna(0), weights=w["n"].clip(lower=1))) if len(w) else np.nan,
            ce=d_ah / c_ah if c_ah > 0.5 * max(d_ah, 1e-9) else np.nan,
            rte=d_wh / c_wh if c_wh > 0.5 * max(d_wh, 1e-9) else np.nan,
        ))
    cp = pd.DataFrame(rows)
    if len(trains):
        cp["r_pulse_mohm"] = np.interp(cp["thru_ah"], trains["thru_ah"], trains["r_first_mohm"])
    else:
        cp["r_pulse_mohm"] = np.nan

    # ---- cell summary ----------------------------------------------------------------
    fit = cp[cp["efc"].notna()]
    slope = np.polyfit(fit["efc"], fit["soh"], 1)[0] if len(fit) >= 3 else np.nan
    r_series = trains["r_first_mohm"].rolling(3, min_periods=1, center=True).median() if len(trains) else pd.Series(dtype=float)
    r0 = float(trains["r_first_mohm"].head(2).median()) if len(trains) else np.nan
    r_last = float(trains["r_first_mohm"].tail(2).median()) if len(trains) else np.nan
    ref_efc = C.REF_EFC
    has_ref = cp["efc"].max() >= ref_efc
    soh_ref = float(np.interp(ref_efc, cp["efc"], cp["soh"])) if has_ref else np.nan
    if len(trains) >= 2 and trains["efc"].max() >= ref_efc * 0.9:
        # median of the first 3 trains: one noisy first pulse must not define the baseline
        r_start = float(trains["r_first_mohm"].iloc[:3].median())
        r_ref = float(np.interp(ref_efc, trains["efc"], r_series.values))
    else:
        r_start, r_ref = np.nan, np.nan
    summ = dict(
        cell=cell, part=part, n_checkpoints=len(cp), n_pulse_trains=len(trains),
        ref_found_by_signature_not_comment=int((~cp["ref_comment_ok"]).sum()),
        ref_efc=ref_efc,
        soh_at_ref_efc=soh_ref,
        days_at_ref_efc=float(np.interp(ref_efc, cp["efc"], cp["days"])) if has_ref else np.nan,
        loss_pct_at_ref_efc=(1 - soh_ref) * 100 if np.isfinite(soh_ref) else np.nan,
        r_start_mohm=r_start, r_at_ref_efc_mohm=r_ref,
        r_growth_pct_at_ref_efc=(r_ref / r_start - 1) * 100 if np.isfinite(r_start) and r_start > 0 else np.nan,
        cap0_ah=cap0, cap_last_ah=float(cp["cap_ah"].iloc[-1]), soh_last=float(cp["soh"].iloc[-1]),
        thru_total_ah=float(dis_ah.sum()), efc_total=float(dis_ah.sum()) / cap0,
        days_total=float(cp["days"].iloc[-1]) if len(cp) else np.nan,
        fade_pct_per_100efc=-slope * 100 * 100 if np.isfinite(slope) else np.nan,
        r0_mohm=r0, r_last_mohm=r_last,
        r_growth_pct=(r_last / r0 - 1) * 100 if r0 and np.isfinite(r0) else np.nan,
        r_max_jump_pct=float((r_series.pct_change().max()) * 100) if len(r_series) > 2 else np.nan,
        # largest train-to-train change of the RAW first-pulse R (abrupt steps = connection / re-seat events)
        r_max_abs_step_pct=float(trains["r_first_mohm"].pct_change().iloc[1:].abs().max() * 100) if len(trains) > 2 else np.nan,
        r_max_abs_step_efc=float(trains["efc"].iloc[int(np.argmax(trains["r_first_mohm"].pct_change().iloc[1:].abs().values)) + 1]) if len(trains) > 2 else np.nan,
        dT_per_A2=float(cp["dT_per_A2"].median()),
        ambient_c=float(cp["ambient_c"].median()),
        load_temp_c=float(cp["load_temp_c"].median()),
        temp_max_c=float(cp["temp_max_c"].max()),
        i_rms_load=float(cp["i_rms_load"].median()),
        ce_median=float(cp["ce"].median()), rte_median=float(cp["rte"].median()),
        temp_valid_frac=float(np.average(s["temp_valid_frac"].fillna(0), weights=s["n"].clip(lower=1))),
    )
    return cp, trains, summ


def ambient_by_hour(steps: pd.DataFrame) -> pd.DataFrame:
    """Rest-end temperature (ambient proxy) by hour of day: a 'time-of-day / HVAC' slice."""
    r = steps[(steps["kind"] == "R") & (steps["duration_s"] >= 1800) & steps["temp_last"].notna()].copy()
    r["end"] = pd.to_datetime(r["date"], format="%d-%b-%Y %H:%M:%S", errors="coerce") + pd.to_timedelta(r["duration_s"], unit="s")
    r["hour"] = r["end"].dt.hour
    r["ambient"] = r["part"].map(lambda p: C.PARTS[int(p)]["ambient"])
    return (r.groupby(["ambient", "hour"])["temp_last"].agg(["median", "count"]).reset_index()
            .rename(columns={"median": "rest_end_temp_c", "count": "n_rests"}))


def run(out_dir: Path, steps: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    from .ingest import load_all_steps
    out_dir = Path(out_dir)
    if steps is None:
        steps = load_all_steps(out_dir)
    cps, trs, sums = [], [], []
    for cell, s in steps.groupby("cell", sort=False):
        cp, tr, sm = cell_features(s)
        cps.append(cp); trs.append(tr); sums.append(sm)
    cp = pd.concat(cps, ignore_index=True)
    tr = pd.concat(trs, ignore_index=True)
    cs = pd.DataFrame(sums)
    for col in ("ambient", "load", "charge", "label"):
        cs[col] = cs["part"].map(lambda p: C.PARTS[int(p)][col])
    order = cs["cell"].str[2:].astype(int)
    cs = cs.iloc[order.argsort()].reset_index(drop=True)
    ambient_by_hour(steps).to_csv(out_dir / "ambient_by_hour.csv", index=False)
    cp.to_csv(out_dir / "checkpoints.csv", index=False)
    tr.to_csv(out_dir / "pulse_resistance.csv", index=False)
    cs.to_csv(out_dir / "cell_features.csv", index=False)
    return cp, tr, cs
