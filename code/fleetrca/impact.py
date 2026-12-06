"""Phase 4: impact in MWh and dollars.

Everything that is not measured comes from ../assumptions.py and is printed next to the
result. Output is ILLUSTRATIVE: it scales lab 18650 behavior to a hypothetical fleet.

Two impact paths:
 A. Faster capacity fade in the worst cohort (measured: extra loss per EFC vs fleet baseline)
    -> lost deliverable MWh in year 1 -> $.
 B. Temperature-sensor dropouts (measured: share of cells with sentinel faults)
    -> derated hours while thermal protection is blind -> lost MWh -> $.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C


def load_assumptions(path: Path | None = None) -> dict:
    path = Path(path) if path else C.PROJECT_ROOT / "assumptions.py"
    spec = importlib.util.spec_from_file_location("assumptions", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return {k: dict(v) for k, v in mod.ASSUMPTIONS.items()}


def measured_inputs(out_dir: Path) -> dict:
    out_dir = Path(out_dir)
    cs = pd.read_csv(out_dir / "cell_features.csv")
    ct = pd.read_csv(out_dir / "cohort_table.csv")
    dq = pd.read_csv(out_dir / "data_quality.csv")
    worst = ct.sort_values("loss_pct_at_200efc", ascending=False).iloc[0]
    base_cells = cs[cs["part"] != worst["part"]]
    baseline = float(base_cells["loss_pct_at_ref_efc"].median())
    extra_pct_per_efc = (float(worst["loss_pct_at_200efc"]) - baseline) / C.REF_EFC
    sensor_share = float((dq["temp_sentinel_frac"] > 0.01).mean())
    return dict(worst_cohort=worst["label"], worst_part=int(worst["part"]),
                worst_loss_pct_200=float(worst["loss_pct_at_200efc"]),
                baseline_loss_pct_200=baseline, extra_loss_pct_per_efc=extra_pct_per_efc,
                sensor_fault_share=sensor_share,
                n_cells_sensor_fault=int((dq["temp_sentinel_frac"] > 0.01).sum()), n_cells=len(dq))


def compute(m: dict, a: dict, value_key: str = "value") -> dict:
    """Pure function: measured inputs + assumptions -> MWh and $."""
    v = lambda k: a[k][value_key] if a[k].get(value_key) is not None else a[k]["value"]
    # A. fade: extra capacity lost by end of year 1 (fraction), field-scaled
    extra_frac_yr = m["extra_loss_pct_per_efc"] / 100 * v("efc_per_year") * v("lab_to_field_fade_scale")
    # average shortfall over the year ~ half of the end-of-year loss (linear fade)
    lost_mwh_per_site = v("site_energy_mwh") * extra_frac_yr / 2 * v("efc_per_year")
    affected_sites = v("num_sites") * v("affected_site_fraction")
    fade_mwh = lost_mwh_per_site * affected_sites
    fade_usd = fade_mwh * v("value_usd_per_mwh")
    # B. sensor dropouts -> derate
    rate = a["sensor_fault_rate_per_site_year"]["value"]
    rate = m["sensor_fault_share"] if rate is None else rate
    derate_mwh_per_event = (v("site_power_mw") * v("derate_fraction") * v("derate_hours_per_sensor_event")
                            * v("dispatch_hours_per_day") / 24)
    sensor_mwh = derate_mwh_per_event * rate * v("num_sites")
    sensor_usd = sensor_mwh * v("value_usd_per_mwh")
    return dict(extra_capacity_loss_frac_yr1=extra_frac_yr, affected_sites=affected_sites,
                fade_lost_mwh_yr1=fade_mwh, fade_usd_yr1=fade_usd,
                sensor_events_per_year=rate * v("num_sites"), sensor_lost_mwh_yr=sensor_mwh, sensor_usd_yr=sensor_usd,
                total_usd_yr1=fade_usd + sensor_usd)


def scenarios(m: dict, a: dict) -> pd.DataFrame:
    rows = []
    for name, key in (("low", "low"), ("base", "value"), ("high", "high")):
        r = compute(m, a, key)
        r["scenario"] = name
        r["value_usd_per_mwh"] = a["value_usd_per_mwh"].get(key, a["value_usd_per_mwh"]["value"])
        rows.append(r)
    return pd.DataFrame(rows)


def sensitivity(m: dict, a: dict, swing: float = 0.5) -> pd.DataFrame:
    """One-at-a-time: move each numeric assumption -/+50% and record the swing in total $."""
    base = compute(m, a)["total_usd_yr1"]
    rows = []
    for k, d in a.items():
        if d.get("value") is None:
            continue
        lo, hi = {kk: dict(vv) for kk, vv in a.items()}, {kk: dict(vv) for kk, vv in a.items()}
        lo[k]["value"] = d["value"] * (1 - swing)
        hi[k]["value"] = d["value"] * (1 + swing)
        tl, th = compute(m, lo)["total_usd_yr1"], compute(m, hi)["total_usd_yr1"]
        rows.append(dict(assumption=k, low_usd=tl, high_usd=th, swing_usd=abs(th - tl), base_usd=base))
    return pd.DataFrame(rows).sort_values("swing_usd", ascending=False)


def run(out_dir: Path, assumptions_path: Path | None = None) -> dict:
    out_dir = Path(out_dir)
    a = load_assumptions(assumptions_path)
    m = measured_inputs(out_dir)
    sc = scenarios(m, a)
    se = sensitivity(m, a)
    sc.to_csv(out_dir / "impact_scenarios.csv", index=False)
    se.to_csv(out_dir / "impact_sensitivity.csv", index=False)
    pd.DataFrame([m]).to_csv(out_dir / "impact_measured_inputs.csv", index=False)
    pd.DataFrame([dict(name=k, value=v.get("value"), low=v.get("low"), high=v.get("high"), unit=v["unit"], note=v["note"])
                  for k, v in a.items()]).to_csv(out_dir / "impact_assumptions_used.csv", index=False)
    return dict(measured=m, scenarios=sc, sensitivity=se, assumptions=a)
