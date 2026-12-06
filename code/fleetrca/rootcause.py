"""Phase 3: first-principles root-cause decision tree + dimension slicing.

The tree is plain if-statements on purpose: every branch can be explained in one sentence.

Physics used
------------
* Heat generation in a cell under load is mostly Joule heating, Q = I^2 * R (plus a smaller
  reversible entropic term). Temperature rise above ambient ~ Q * R_thermal. So
  "dT per A^2" ~ R_cell * R_thermal: it goes up if the cell's resistance rises OR if the heat
  path to ambient (cooling/HVAC/fixture) gets worse.
* Pulse resistance (dV/dI at the start of a 1 A pulse) = ohmic + fast charge-transfer
  resistance. It grows with SEI growth, loss of active material and electrolyte loss, and
  ALSO with bad contacts/connections (which add series resistance abruptly, not gradually).
* Capacity fade with flat resistance points to loss of lithium inventory (LLI): cyclable
  lithium consumed by side reactions (SEI formation), which is accelerated by temperature,
  high state of charge and throughput.
* Physically impossible readings (temperature ~ -4094 C) or labels that disagree with the
  measured current are instrumentation/logging problems, not cell problems.
* Resistance that FALLS with age is not an aging signature; it points at the measurement
  path (contact settling, fixture, temperature at the time of the test).

What this tree cannot do: it cannot prove a mechanism. Confirmation needs teardown,
impedance spectroscopy, or site logs/schematics. Findings are ranked hypotheses.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

ABRUPT_R_STEP_PCT = 15.0      # train-to-train R change bigger than this = abrupt event


@dataclass
class Finding:
    scope: str                 # cell id or cohort label
    kind: str                  # 'cell' | 'cohort' | 'instrumentation' | 'logging'
    level: str                 # 'alert' | 'watch' | 'info'
    branch: str                # decision-tree branch id
    cause: str
    confidence: str
    evidence: list = field(default_factory=list)
    cannot_rule_out: list = field(default_factory=list)
    next_checks: list = field(default_factory=list)
    pattern: str = ""
    metrics: dict = field(default_factory=dict)


def _sig(sc: pd.DataFrame, cell: str, metric: str) -> pd.Series | None:
    r = sc[(sc["cell"] == cell) & (sc["metric"] == metric)]
    return r.iloc[0] if len(r) else None


def _ev(row) -> str:
    return (f"{row['label']}: {row['value']:.2f} {row['unit']} (fleet median {row['fleet_median']:.2f}, "
            f"cohort-peers median {row['cohort_median_others']:.2f}; fleet z {row['fleet_z']:.1f}, peer z {row['peer_z']:.1f})")


def diagnose_cell(cell: str, sc: pd.DataFrame, cs: pd.DataFrame) -> list[Finding]:
    f = cs[cs["cell"] == cell].iloc[0]
    L, R, T = (_sig(sc, cell, m) for m in ("capacity_loss", "resistance_growth", "thermal"))
    act = lambda r, side=None: r is not None and r["level"] in ("alert", "watch") and (side is None or r["side"] == side)
    Lh, Rh, Rl, Th = act(L, "high"), act(R, "high"), act(R, "low"), act(T, "high")
    Tl = act(T, "low")
    level = "alert" if any(r is not None and r["level"] == "alert" for r in (L, R, T)) else "watch"
    abrupt = pd.notna(f["r_max_abs_step_pct"]) and f["r_max_abs_step_pct"] > ABRUPT_R_STEP_PCT
    peers = cs[(cs["part"] == f["part"]) & (cs["cell"] != cell)]
    out: list[Finding] = []
    pattern = "; ".join(sorted({r["pattern"] for r in (L, R, T) if act(r)}))
    m = dict(loss_pct_at_ref_efc=f["loss_pct_at_ref_efc"], r_growth_pct=f["r_growth_pct_at_ref_efc"],
             r_start_mohm=f["r_start_mohm"], dT_per_A2=f["dT_per_A2"], r_max_abs_step_pct=f["r_max_abs_step_pct"])

    if Rl:
        elevated_start = f["r_start_mohm"] > 1.2 * peers["r_start_mohm"].median()
        out.append(Finding(cell, "cell", level, "B1 resistance falls with age",
            "Measurement path, not cell aging: elevated initial contact/connection resistance that settled"
            if elevated_start else "Measurement drift in the resistance path (contact, fixture or test temperature)",
            "medium" if elevated_start else "low",
            [_ev(R), f"Initial pulse R {f['r_start_mohm']:.1f} mOhm vs cohort-peer median {peers['r_start_mohm'].median():.1f} mOhm",
             f"Largest train-to-train R change {f['r_max_abs_step_pct']:.1f}% near {f['r_max_abs_step_efc']:.0f} EFC"],
            ["break-in/formation effect in the cell", "different fixture or probe position for this channel"],
            ["Inspect cell holder / tab contact and torque on this channel", "Repeat the pulse test after re-seating",
             "Compare 4-wire sense vs force voltage if available"], pattern, m))
    if Rh and Th:
        out.append(Finding(cell, "cell", level, "B2 resistance up + heat up",
            "Connection/contact resistance (abrupt step seen)" if abrupt else "Impedance-growth aging (SEI growth / loss of active material) generating extra I^2R heat",
            "medium", [_ev(R), _ev(T)], ["cooling path degradation coinciding with aging"],
            ["Check busbar/tab joints (IR camera, torque)", "Compare R step timing with maintenance log"], pattern, m))
    elif Th and not Rh:
        amb_gap = f["ambient_c"] - peers["ambient_c"].median()
        out.append(Finding(cell, "cell", level, "B3 heat up, resistance flat",
            "Thermal environment (ambient/cooling/heat path) rather than the cell" + (f"; ambient {amb_gap:+.1f} degC vs peers" if abs(amb_gap) > 1 else ""),
            "medium", [_ev(T), f"Ambient estimate {f['ambient_c']:.1f} degC vs peers {peers['ambient_c'].median():.1f} degC"],
            ["thermocouple placement differences"], ["Check HVAC/fan, inlet-outlet delta-T, enclosure airflow", "Check sensor mounting"], pattern, m))
    if Tl:
        out.append(Finding(cell, "cell", level, "B3b barely heats under load",
            "Temperature sensor poorly coupled to the cell (detached/insulated)", "low", [_ev(T)], ["genuinely better cooling"],
            ["Check thermistor contact"], pattern, m))
    if Lh and Rh and not Th:
        out.append(Finding(cell, "cell", level, "B5 capacity loss + resistance growth",
            "Connection/contact problem (abrupt R step)" if abrupt else "Impedance-driven aging (SEI growth / loss of active material)",
            "medium", [_ev(L), _ev(R)], ["electrolyte dry-out", "lithium plating"], ["Trend R at fixed SOC and temperature", "Teardown sample if available"], pattern, m))
    elif Lh and not Rh:
        out.append(Finding(cell, "cell", level, "B4 capacity loss, resistance flat",
            "Loss of lithium inventory (side reactions consuming cyclable lithium)", "medium",
            [_ev(L)] + ([_ev(R)] if R is not None else []), ["capacity-measurement drift (check reference test conditions)"],
            ["Compare duty (RMS current, depth, rest time) with peers", "Check time at high SOC / high temperature"], pattern, m))
    elif Rh and not Lh and not Th:
        out.append(Finding(cell, "cell", level, "B6 resistance up, capacity normal",
            "Early impedance rise (power fade precedes energy fade)" + ("; abrupt step suggests connection" if abrupt else ""),
            "low", [_ev(R)] + ([f"Abrupt R change {f['r_max_abs_step_pct']:.1f}% near {f['r_max_abs_step_efc']:.0f} EFC"] if abrupt else []),
            ["measurement scatter (pulse R is noisy at +/-10%)"], ["Watch: re-test at next reference check"], pattern, m))
    if abrupt and not any(x.branch.startswith(("B2", "B5", "B6", "B1")) for x in out) and (Rh or Rl or Lh):
        out.append(Finding(cell, "cell", "watch", "B6b abrupt resistance step",
            "Discrete event in the series path (re-seat, connection change)", "low",
            [f"Train-to-train R change {f['r_max_abs_step_pct']:.1f}% near {f['r_max_abs_step_efc']:.0f} EFC"], [], ["Check test log for interruptions"], pattern, m))
    return out


def eta_squared(df: pd.DataFrame, col: str, factor: str) -> float:
    d = df[[col, factor]].dropna()
    if d[factor].nunique() < 2:
        return np.nan
    grand = d[col].mean()
    ss_t = ((d[col] - grand) ** 2).sum()
    ss_b = sum(len(g) * (g[col].mean() - grand) ** 2 for _, g in d.groupby(factor))
    return float(ss_b / ss_t) if ss_t > 0 else np.nan


def slice_dimensions(cs: pd.DataFrame) -> pd.DataFrame:
    """Share of between-cell variance explained by each operating dimension (eta squared)."""
    d = cs.copy()
    d.loc[d["temp_valid_frac"] < 0.95, "dT_per_A2"] = np.nan
    rows = []
    for scope, sub in (("all 28 cells (parts 1-7)", d), ("2x2 design, parts 4-7 (16 cells)", d[d["part"].isin([4, 5, 6, 7])])):
        for col in ("loss_pct_at_ref_efc", "r_growth_pct_at_ref_efc", "dT_per_A2"):
            for factor in ("ambient", "load", "charge", "part"):
                if factor == "charge" and sub["charge"].nunique() < 2:
                    continue
                rows.append(dict(scope=scope, metric=col, factor=factor, eta_sq=eta_squared(sub, col, factor)))
    return pd.DataFrame(rows)


def cohort_table(cs: pd.DataFrame) -> pd.DataFrame:
    d = cs.copy()
    d.loc[d["temp_valid_frac"] < 0.95, "dT_per_A2"] = np.nan
    g = d.groupby(["part", "label", "ambient", "load"]).agg(
        cells=("cell", "count"), loss_pct_at_200efc=("loss_pct_at_ref_efc", "median"),
        r_growth_pct_at_200efc=("r_growth_pct_at_ref_efc", "median"), dT_per_A2=("dT_per_A2", "median"),
        i_rms_load_A=("i_rms_load", "median"), ambient_c=("ambient_c", "median"),
        days_to_200efc=("days_at_ref_efc", "median")).reset_index()
    return g


def diagnose_cohorts(cs: pd.DataFrame, sc: pd.DataFrame, sl: pd.DataFrame) -> list[Finding]:
    """B7 (my own branch): a cohort pattern means the cause is the OPERATING CONDITION shared by
    that group, so the fix is a policy (dispatch, charge, thermal setpoint), not a part swap."""
    out = []
    ct = cohort_table(cs)
    fleet_med = cs["loss_pct_at_ref_efc"].median()
    worst = ct.sort_values("loss_pct_at_200efc", ascending=False).iloc[0]
    pat = sc[(sc["pattern"] == "cohort pattern") & (sc["part"] == worst["part"])]
    two = sl[(sl["scope"].str.startswith("2x2")) & (sl["metric"] == "loss_pct_at_ref_efc") & sl["factor"].isin(["ambient", "load"])]
    top = two.sort_values("eta_sq", ascending=False).iloc[0] if len(two) else None
    sub = cs[cs["part"].isin([4, 5, 6, 7])]
    by_amb = sub.groupby("ambient")["loss_pct_at_ref_efc"].median()
    by_load = sub.groupby("load")["loss_pct_at_ref_efc"].median()
    ev = [f"{worst['label']}: median capacity loss {worst['loss_pct_at_200efc']:.1f}% at 200 EFC vs fleet median {fleet_med:.1f}%",
          f"Cells in this cohort on the watch/alert list: {', '.join(sorted(set(pat['cell']))) or 'none'}",
          "2x2 slice (parts 4-7), median loss at 200 EFC: " + ", ".join(f"{k} {v:.1f}%" for k, v in by_amb.items())
          + " | " + ", ".join(f"{k} {v:.1f}%" for k, v in by_load.items())]
    rho = cs[["days_at_ref_efc", "loss_pct_at_ref_efc"]].corr(method="spearman").iloc[0, 1]
    rho_x1 = cs[cs["part"] != 1][["days_at_ref_efc", "loss_pct_at_ref_efc"]].corr(method="spearman").iloc[0, 1]
    ev.append(f"Calendar-time check: Spearman(days to 200 EFC, loss) = {rho:.2f} for all 28 cells but {rho_x1:.2f} "
              f"without part 1, so calendar time alone does not explain the ranking")
    p1 = ct[ct["part"] == 1].iloc[0]
    ev.append(f"Charge pattern matters: part 1 (random-walk charge AND discharge, no full CC-CV charges) has the lowest "
              f"loss ({p1['loss_pct_at_200efc']:.1f}%); charge mode explains eta^2 = "
              f"{sl[(sl['scope'].str.startswith('all')) & (sl['metric'] == 'loss_pct_at_ref_efc') & (sl['factor'] == 'charge')]['eta_sq'].iloc[0]:.2f} of loss variance across 28 cells")
    if top is not None:
        ev.append(f"Largest explained share of loss variance in the 2x2 design: {top['factor']} (eta^2 = {top['eta_sq']:.2f})")
    out.append(Finding(worst["label"], "cohort", "watch" if len(pat) else "info", "B7 cohort pattern -> operating condition",
        "Shared operating condition of this cohort drives faster fade (usage/duty, not a defective cell)",
        "medium" if len(pat) >= 2 else "low", ev,
        ["capacity measured at the test ambient (40C cells read higher capacity)", "only 4 cells per cohort",
         "different calendar time: 40C cohorts reached 200 EFC in fewer days"],
        ["Compare duty-cycle statistics (RMS current, rest time, depth) across cohorts",
         "Run a controlled A/B on dispatch or charge policy"], "cohort pattern",
        dict(loss_pct_at_200efc=worst["loss_pct_at_200efc"], fleet_median=fleet_med, part=int(worst["part"]))))
    return out


def diagnose_data_quality(dqf: pd.DataFrame) -> list[Finding]:
    out = []
    for _, r in dqf.iterrows():
        if r["issue"].startswith("temperature"):
            out.append(Finding(r["cell"], "instrumentation", "alert" if r["value"] > 0.1 else "watch",
                "B0 impossible readings -> instrumentation",
                "Temperature channel dropout: logger writes a ~-4094 degC sentinel (likely an open thermistor / ADC full-scale code)",
                "high", [r["detail"]], ["genuine sensor failure vs logger configuration"],
                ["Check thermistor wiring/connector on this channel", "Confirm sentinel code with the DAQ vendor",
                 "Thermal protection is blind while this persists: treat as a safety item"], "instrumentation",
                dict(masked_frac=r["value"])))
        elif r["value"] >= 100:
            out.append(Finding(r["cell"], "logging", "info", "B0b labels disagree with measurement",
                "Step comments are misaligned with the measured current (logging/metadata defect)", "high",
                [r["detail"]], [], ["Classify steps by measured signals, never by comment alone",
                                    "Report to the data owner"], "logging", dict(mismatched_steps=r["value"])))
    return out


def run(out_dir: Path) -> list[Finding]:
    out_dir = Path(out_dir)
    cs = pd.read_csv(out_dir / "cell_features.csv")
    sc = pd.read_csv(out_dir / "anomaly_scores.csv")
    dqf = pd.read_csv(out_dir / "data_quality_findings.csv")
    sl = slice_dimensions(cs)
    sl.to_csv(out_dir / "slicing_eta_squared.csv", index=False)
    cohort_table(cs).to_csv(out_dir / "cohort_table.csv", index=False)
    findings: list[Finding] = []
    for cell in sc.loc[sc["level"].isin(["alert", "watch"]), "cell"].unique():
        findings += diagnose_cell(cell, sc, cs)
    findings += diagnose_cohorts(cs, sc, sl)
    findings += diagnose_data_quality(dqf)
    order = {"alert": 0, "watch": 1, "info": 2}
    findings.sort(key=lambda f: (order[f.level], f.kind != "instrumentation", f.scope))
    pd.DataFrame([asdict(f) for f in findings]).to_json(out_dir / "findings.json", orient="records", indent=2)
    return findings
