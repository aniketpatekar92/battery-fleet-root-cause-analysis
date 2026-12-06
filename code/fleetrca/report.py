"""Phase 5: plots + fleet report + one Markdown playbook per finding.

Uses matplotlib and string.Template only (no Jinja dependency).
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from string import Template

import numpy as np
import pandas as pd

from . import config as C

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PART_COLORS = {1: "#6b7280", 2: "#2563eb", 3: "#0891b2", 4: "#dc2626", 5: "#f59e0b", 6: "#b91c1c", 7: "#7c3aed"}


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def make_plots(out_dir: Path) -> dict:
    out_dir = Path(out_dir)
    pdir = out_dir / "plots"
    pdir.mkdir(exist_ok=True, parents=True)
    cp = pd.read_csv(out_dir / "checkpoints.csv")
    cs = pd.read_csv(out_dir / "cell_features.csv")
    tr = pd.read_csv(out_dir / "pulse_resistance.csv")
    sc = pd.read_csv(out_dir / "anomaly_scores.csv")
    dq = pd.read_csv(out_dir / "data_quality.csv")
    sl = pd.read_csv(out_dir / "slicing_eta_squared.csv")
    val = pd.read_csv(out_dir / "injected_fault_validation.csv")
    amb = pd.read_csv(out_dir / "ambient_by_hour.csv")
    paths = {}

    fig, ax = plt.subplots(figsize=(8, 4.6))
    for cell, g in cp.groupby("cell"):
        p = int(g["part"].iloc[0])
        ax.plot(g["efc"], g["soh"] * 100, color=PART_COLORS[p], alpha=0.8, lw=1.2)
    for p, meta in C.PARTS.items():
        ax.plot([], [], color=PART_COLORS[p], label=meta["label"])
    ax.axvline(C.REF_EFC, ls="--", color="k", lw=0.8)
    ax.text(C.REF_EFC + 5, 97, f"{C.REF_EFC:.0f} EFC comparison point", fontsize=8)
    ax.set_xlabel("Equivalent full cycles (cumulative discharge Ah / initial capacity)")
    ax.set_ylabel("SOH (% of first 1 A reference capacity)")
    ax.set_title("Capacity fade of all 28 cells (NASA RW lab data)")
    ax.legend(fontsize=7, ncol=2)
    ax.grid(alpha=0.3)
    paths["soh"] = pdir / "soh_vs_efc.png"; _save(fig, paths["soh"])

    def bar(metric_col, title, ylabel, key, metric):
        d = cs.sort_values(["part", "cell"]).copy()
        if metric == "thermal":
            d.loc[d["temp_valid_frac"] < 0.95, metric_col] = np.nan
        lv = sc[sc["metric"] == metric].set_index("cell")["level"]
        fig, ax = plt.subplots(figsize=(9, 3.8))
        x = np.arange(len(d))
        colors = [PART_COLORS[int(p)] for p in d["part"]]
        ax.bar(x, d[metric_col].fillna(0), color=colors,
               edgecolor=["black" if lv.get(c) in ("alert", "watch") else "none" for c in d["cell"]],
               linewidth=[2 if lv.get(c) in ("alert", "watch") else 0 for c in d["cell"]],
               hatch=None)
        for xi, (c, v) in enumerate(zip(d["cell"], d[metric_col])):
            if pd.isna(v):
                ax.text(xi, 0, "n/a", ha="center", va="bottom", fontsize=7, rotation=90)
            elif lv.get(c) in ("alert", "watch"):
                ax.text(xi, v, lv.get(c), ha="center", va="bottom", fontsize=7)
        ax.set_xticks(x, d["cell"], rotation=90, fontsize=8)
        ax.set_ylabel(ylabel); ax.set_title(title); ax.grid(axis="y", alpha=0.3)
        ax.axhline(np.nanmedian(d[metric_col]), color="k", lw=0.8, ls="--")
        paths[key] = pdir / f"{key}.png"; _save(fig, paths[key])

    bar("loss_pct_at_ref_efc", "Capacity loss at 200 EFC (outlined = watch/alert)", "% of initial capacity", "loss_by_cell", "capacity_loss")
    bar("r_growth_pct_at_ref_efc", "1 A pulse-resistance growth at 200 EFC (outlined = watch/alert)", "% vs first 3 tests", "rgrowth_by_cell", "resistance_growth")
    bar("dT_per_A2", "Temperature rise above ambient per A^2 under random-walk load (n/a = sensor data invalid)", "degC / A^2", "thermal_by_cell", "thermal")

    fig, ax = plt.subplots(figsize=(8, 4.2))
    for cell, g in tr.groupby("cell"):
        p = int(cs.loc[cs["cell"] == cell, "part"].iloc[0])
        hl = cell in ("RW1", "RW7")
        col = {"RW1": "black", "RW7": "#16a34a"}.get(cell, PART_COLORS[p])
        ax.plot(g["efc"], g["r_first_mohm"], color=col, alpha=1 if hl else 0.35, lw=2.2 if hl else 0.9,
                marker="o" if hl else None, ms=3)
        if hl:
            ax.annotate(cell, (g["efc"].iloc[0], g["r_first_mohm"].iloc[0]), fontsize=8)
    ax.set_xlabel("EFC"); ax.set_ylabel("First-pulse resistance (mOhm)")
    ax.set_title("1 A pulse resistance vs age (RW1 and RW7 highlighted)"); ax.grid(alpha=0.3)
    paths["rtrend"] = pdir / "r_pulse_trend.png"; _save(fig, paths["rtrend"])

    fig, ax = plt.subplots(figsize=(8, 3.4))
    d = dq.sort_values("cell", key=lambda s: s.str[2:].astype(int))
    ax.bar(d["cell"], d["temp_sentinel_frac"] * 100, color=["#dc2626" if v > 0 else "#9ca3af" for v in d["temp_sentinel_frac"]])
    ax.set_ylabel("% temperature samples masked"); ax.set_title("Temperature sentinel values (~ -4094 degC) by cell")
    ax.tick_params(axis="x", rotation=90, labelsize=8); ax.grid(axis="y", alpha=0.3)
    paths["sentinel"] = pdir / "temp_sentinels.png"; _save(fig, paths["sentinel"])

    fig, ax = plt.subplots(figsize=(8, 3.6))
    s2 = sl[sl["scope"].str.startswith("all")].pivot(index="metric", columns="factor", values="eta_sq")
    im = ax.imshow(s2.values, cmap="Reds", vmin=0, vmax=1)
    ax.set_xticks(range(len(s2.columns)), s2.columns); ax.set_yticks(range(len(s2.index)), s2.index, fontsize=8)
    for i in range(s2.shape[0]):
        for j in range(s2.shape[1]):
            ax.text(j, i, f"{s2.values[i, j]:.2f}", ha="center", va="center", fontsize=9)
    ax.set_title("Share of variance explained by each dimension (eta^2), 28 cells")
    fig.colorbar(im, ax=ax, fraction=0.03)
    paths["slice"] = pdir / "slicing_eta2.png"; _save(fig, paths["slice"])

    fig, ax = plt.subplots(figsize=(7, 3.6))
    for fault, g in val[val["fault"] != "none (real data)"].groupby("fault"):
        ax.plot(g["threshold"], g["rate"] * 100, marker="o", label=f"recall: {fault}")
    real = val[val["fault"] == "none (real data)"]
    ax2 = ax.twinx(); ax2.bar(real["threshold"], real["detected"], width=0.15, alpha=0.3, color="k", label="real cells alerted")
    ax.axvline(C.ROBUST_Z_THRESHOLD, ls="--", color="k", lw=0.8)
    ax.set_xlabel("robust-z alert threshold"); ax.set_ylabel("% injected faults detected"); ax2.set_ylabel("real cells alerted")
    ax.set_title("Threshold calibration with injected faults (SYNTHETIC perturbations)")
    ax.legend(fontsize=7, loc="lower left"); ax.grid(alpha=0.3)
    paths["calib"] = pdir / "threshold_calibration.png"; _save(fig, paths["calib"])

    fig, ax = plt.subplots(figsize=(7, 3.2))
    for a_, g in amb.groupby("ambient"):
        ax.plot(g["hour"], g["rest_end_temp_c"], marker="o", label=a_)
    ax.set_xlabel("hour of day (lab local)"); ax.set_ylabel("rest-end temperature (degC)")
    ax.set_title("Ambient proxy by time of day (long rests)"); ax.legend(); ax.grid(alpha=0.3)
    paths["ambient"] = pdir / "ambient_by_hour.png"; _save(fig, paths["ambient"])

    # reference discharge curves for a few cells: first vs last checkpoint
    fig, ax = plt.subplots(figsize=(7, 3.8))
    for cell, col in (("RW15", PART_COLORS[7]), ("RW21", PART_COLORS[6])):
        f = out_dir / "steps" / f"{cell}_refcurves.csv.gz"
        if not f.exists():
            continue
        rc = pd.read_csv(f)
        ids = sorted(rc["step_idx"].unique())
        for sid, ls in ((ids[0], "-"), (ids[-1], "--")):
            g = rc[rc["step_idx"] == sid].sort_values("rt")
            ah = np.concatenate([[0], np.cumsum(np.diff(g["rt"]) * -g["i"].values[1:] / 3600)])
            ax.plot(ah, g["v"], ls=ls, color=col, label=f"{cell} {'first' if sid == ids[0] else 'last'} ref.")
    ax.set_xlabel("Ah discharged at 1 A"); ax.set_ylabel("Voltage (V)"); ax.legend(fontsize=8)
    ax.set_title("Reference discharge curves, first vs last"); ax.grid(alpha=0.3)
    paths["curves"] = pdir / "ref_curves.png"; _save(fig, paths["curves"])
    return paths


FIELD_STEPS = {
    "B0 ": ["Check thermistor connector and harness on the affected channel; measure resistance at room temperature.",
            "Confirm the logger/BMS sentinel code (-4094 is consistent with a 12-bit full-scale/open-circuit code; verify with vendor).",
            "Until fixed: run the unit on a conservative thermal derate; thermal protection cannot see this cell.",
            "Replace the sensor, verify readings against a neighbouring sensor for 24 h, then clear the derate."],
    "B0b": ["No site visit. Data issue: re-label steps from measured current in the ingest layer.",
            "Open a ticket with the data owner/logging firmware team with the list of mismatched steps."],
    "B1 ": ["Inspect the cell holder / module connection on this channel: torque, corrosion, contact area.",
            "Re-seat and repeat the pulse test; compare 4-wire sense vs force voltage.",
            "Check whether the R drop coincides with a maintenance or test-rig event in the log."],
    "B2 ": ["IR-camera scan of joints under load; compare with peers.", "Torque check of busbar/tab joints.",
            "If gradual and joints are fine: schedule capacity/impedance test and consider module replacement."],
    "B3 ": ["Check HVAC/fan operation, filters, inlet-outlet delta-T at the enclosure.",
            "Compare ambient logs and sensor placement with peer units at the same site."],
    "B4 ": ["No hardware action. Pull duty-cycle history (RMS current, time at high SOC, temperature).",
            "Compare with peers; if duty is the outlier, adjust dispatch/SOC window."],
    "B5 ": ["Trend resistance at fixed SOC and temperature at the next service visit.",
            "Check joints first (cheap); if fine, treat as aging and plan augmentation."],
    "B6 ": ["Watch only: re-test at next reference check.", "If an abrupt step was seen, check the service/test log around that date."],
    "B6b": ["Check the test or service log around the step date for a re-seat or interruption."],
    "B7 ": ["Fleet-level, not a site visit: pull duty-cycle stats for every unit in the cohort.",
            "Propose a controlled A/B on the shared operating condition (charge policy, SOC window, thermal setpoint)."],
}
REQS = {
    "B0 ": ["Hardware: redundant temperature sensing per module so a single open thermistor does not blind protection.",
            "Firmware: treat out-of-range codes as FAULT (never as a temperature); raise an alarm within one sample.",
            "Manufacturing: end-of-line check of every thermistor channel against ambient.",
            "Field service: sensor-replacement procedure + post-repair 24 h comparison check.",
            "SCADA/Netops: alarm on 'sensor invalid' distinct from 'over-temperature'."],
    "B0b": ["Software/logging: step labels must be generated from the controller state, and validated against measured current.",
            "Data pipeline: classify steps by measured signals; count and report mismatches every run."],
    "B1 ": ["Hardware: specify contact resistance and torque for the cell/module connection; add 4-wire sense where missing.",
            "Field service: torque-and-re-test step in the commissioning checklist.",
            "Software: alert when resistance FALLS by more than the noise band (it is a measurement-path signal)."],
    "B2 ": ["Hardware: joint design review if connection-type; Manufacturing: torque audit.",
            "Software: alert on joint-temperature delta vs peers."],
    "B3 ": ["Hardware/HVAC: cooling capacity margin at the site's max ambient.", "SCADA: log ambient and HVAC state at 1-min resolution."],
    "B4 ": ["Software/dispatch: limit time at high SOC and temperature for this duty profile.",
            "Field data: monthly capacity estimate per unit to track the trend."],
    "B5 ": ["Software: trend impedance per unit monthly; augmentation planning when SOH < threshold."],
    "B6 ": ["Software: keep on watch list; promote to alert if growth continues at next check."],
    "B6b": ["Software: log every re-seat/maintenance event so resistance steps can be explained automatically."],
    "B7 ": ["Software/dispatch: candidate policy change for the cohort's operating condition (to be A/B tested).",
            "Product/design: feed the per-cohort fade rates into warranty and augmentation models."],
}
MONITOR = {
    "B0 ": "Alert when >1% of a sensor's samples in 1 h are outside -40..100 degC. Dedupe per sensor; page once, then hourly digest.",
    "B0b": "Report count of label/measurement mismatches per ingest run; fail the run if a reference test is unrecoverable.",
    "B1 ": f"Alert when pulse-R falls by > {C.ROBUST_Z_THRESHOLD} robust z vs cohort peers, or changes > 15% between consecutive tests.",
    "B2 ": f"Alert when R growth and dT/A^2 both exceed {C.WATCH_Z_THRESHOLD} robust z vs cohort peers.",
    "B3 ": f"Alert when dT/A^2 exceeds {C.ROBUST_Z_THRESHOLD} robust z with flat R; dedupe per site.",
    "B4 ": f"Watch when capacity loss at matched EFC exceeds {C.WATCH_Z_THRESHOLD} robust z; alert at {C.ROBUST_Z_THRESHOLD}.",
    "B5 ": f"Alert when both capacity loss and R growth exceed {C.WATCH_Z_THRESHOLD} robust z.",
    "B6 ": f"Watch when R growth exceeds {C.WATCH_Z_THRESHOLD} robust z; re-evaluate at next reference test.",
    "B6b": "Flag any train-to-train pulse-R change > 15%.",
    "B7 ": "Monthly cohort report: median loss at matched EFC per cohort; alert when a cohort's median exceeds fleet by > 25%.",
}


def _bullets(xs):
    return "\n".join(f"- {x}" for x in xs) if xs else "- none"


def _impact_text(f, imp):
    sc = imp["scenarios"].set_index("scenario")
    m = imp["measured"]
    if f["branch"].startswith("B7"):
        return (f"Measured: {m['worst_cohort']} lost {m['worst_loss_pct_200']:.1f}% at 200 EFC vs {m['baseline_loss_pct_200']:.1f}% "
                f"for all other cells, i.e. {m['extra_loss_pct_per_efc']:.3f} extra percentage points per EFC.\n\n"
                f"Scaled with assumptions.py ({int(sc.loc['base','affected_sites'])} affected sites): "
                f"**{sc.loc['base','fade_lost_mwh_yr1']:,.0f} MWh** of lost deliverable energy in year 1, "
                f"**${sc.loc['low','fade_usd_yr1']/1e6:.1f}M / ${sc.loc['base','fade_usd_yr1']/1e6:.1f}M / ${sc.loc['high','fade_usd_yr1']/1e6:.1f}M** "
                f"(low/base/high $/MWh). ILLUSTRATIVE, scaled from lab cells.")
    if f["branch"].startswith("B0 "):
        return (f"Measured: {m['n_cells_sensor_fault']} of {m['n_cells']} lab cells ({m['sensor_fault_share']:.1%}) had a "
                f"temperature-sentinel fault. Used as a per-site-year event rate (lab proxy): "
                f"{sc.loc['base','sensor_events_per_year']:.0f} derate events/yr across the fleet, "
                f"**{sc.loc['base','sensor_lost_mwh_yr']:,.0f} MWh/yr**, "
                f"**${sc.loc['low','sensor_usd_yr']/1e3:.0f}k / ${sc.loc['base','sensor_usd_yr']/1e3:.0f}k / ${sc.loc['high','sensor_usd_yr']/1e3:.0f}k** per year. "
                f"ILLUSTRATIVE.")
    if f["branch"].startswith("B0b"):
        return "No energy impact. Analysis risk: a comment-based parser would mis-identify reference tests and corrupt SOH."
    lp = f["metrics"].get("loss_pct_at_ref_efc")
    if lp is not None and np.isfinite(lp):
        extra = lp - imp["measured"]["baseline_loss_pct_200"]
        return (f"Single unit. Capacity loss at 200 EFC {lp:.1f}% vs fleet baseline {m['baseline_loss_pct_200']:.1f}% "
                f"({extra:+.1f} points). For one {imp['assumptions']['site_energy_mwh']['value']:.0f} MWh site that is "
                f"{abs(extra)/100*imp['assumptions']['site_energy_mwh']['value']:.1f} MWh of capacity {'below' if extra>0 else 'above'} baseline "
                f"at the same age (ILLUSTRATIVE, lab-scaled). Main value of acting early is avoiding an unplanned outage.")
    return "Not quantified (watch item)."


def write_playbooks(out_dir: Path, findings: list[dict], imp: dict, plots: dict) -> list[Path]:
    out_dir = Path(out_dir)
    pb = out_dir / "playbooks"
    pb.mkdir(exist_ok=True)
    tmpl = Template((C.PROJECT_ROOT / "templates" / "playbook.md.tmpl").read_text())
    written = []
    for n, f in enumerate(findings, 1):
        key = f["branch"][:3] if f["branch"][:3] in FIELD_STEPS else f["branch"][:2] + " "
        plot_refs = {"B0 ": ["sentinel"], "B0b": [], "B1 ": ["rtrend"], "B6 ": ["rtrend", "rgrowth_by_cell"],
                     "B4 ": ["loss_by_cell", "soh"], "B5 ": ["loss_by_cell", "rgrowth_by_cell"], "B7 ": ["soh", "loss_by_cell", "slice"],
                     "B3 ": ["thermal_by_cell"], "B2 ": ["thermal_by_cell", "rgrowth_by_cell"], "B6b": ["rtrend"]}.get(key, [])
        plots_md = "\n".join(f"![{p}](../plots/{Path(plots[p]).name})" for p in plot_refs if p in plots)
        scope = f["scope"]
        sym = {"instrumentation": f"Cell {scope}: temperature channel reports physically impossible values.",
               "logging": f"Cell {scope}: step labels in the raw log do not match the measured current.",
               "cohort": f"Cohort '{scope}' fades faster than the rest of the fleet at the same age (200 EFC).",
               "cell": f"Cell {scope}: {f['level']} on the {f['branch'].split(' ',1)[1]} signature."}[f["kind"]]
        cust = {"instrumentation": "One temperature sensor on your system stopped reporting valid data. The battery itself shows no "
                                   "sign of damage. We will replace the sensor; until then the system runs with a small, "
                                   "conservative power limit so it stays safe.",
                "logging": "No customer impact. This is an internal data-labeling issue that we have corrected in our analysis tools.",
                "cohort": "Units operated under this usage pattern are losing capacity faster than our other units. "
                          "We are testing an operating-policy change and will share results before changing your dispatch.",
                "cell": "One unit is behaving differently from its peers. We are checking the connection and measurement path "
                        "at the next service visit; no action is needed from you."}[f["kind"]]
        title = f"{scope}: {f['cause']}"
        txt = tmpl.substitute(
            title=title, generated=datetime.now().strftime("%Y-%m-%d %H:%M"), level=f["level"], branch=f["branch"],
            symptom=sym, evidence=_bullets(f["evidence"]), plots=plots_md, cause=f["cause"], confidence=f["confidence"],
            pattern=f["pattern"] or "n/a", cannot_rule_out=_bullets(f["cannot_rule_out"]), impact=_impact_text(f, imp),
            field_steps=_bullets(FIELD_STEPS.get(key, f["next_checks"])), requirements=_bullets(REQS.get(key, [])),
            monitoring=MONITOR.get(key, "Keep on watch list."), customer=cust, open_questions=_bullets(f["next_checks"]))
        slug = f"{n:02d}_{scope.replace(' ', '_').replace(',', '')}_{f['branch'][:3].strip()}.md"
        p = pb / slug
        p.write_text(txt)
        written.append(p)
    return written


def write_report(out_dir: Path, findings: list[dict], imp: dict, plots: dict, playbooks: list[Path]) -> Path:
    out_dir = Path(out_dir)
    dq = pd.read_csv(out_dir / "data_quality.csv")
    cs = pd.read_csv(out_dir / "cell_features.csv")
    sc = pd.read_csv(out_dir / "anomaly_scores.csv")
    ct = pd.read_csv(out_dir / "cohort_table.csv")
    val = pd.read_csv(out_dir / "injected_fault_validation.csv")
    sl = pd.read_csv(out_dir / "slicing_eta_squared.csv")
    iso = pd.read_csv(out_dir / "iforest.csv") if (out_dir / "iforest.csv").exists() else None
    m, scn = imp["measured"], imp["scenarios"].set_index("scenario")
    thr = C.ROBUST_Z_THRESHOLD
    v_at = val[val["threshold"] == thr].set_index("fault")
    L = []
    L.append("# Battery fleet root-cause report (auto-generated)\n")
    L.append(f"Generated {datetime.now():%Y-%m-%d %H:%M}. Data: NASA PCoE Randomized Battery Usage Data Set (Bole, Kulkarni, Daigle), "
             f"all 7 parts. **Lab 18650 cells, not Megapack; a proxy for fleet data.**\n")
    L.append("## 1. Data ingested and quality\n")
    L.append(f"- Cells: **{len(dq)}** in 7 test groups; steps: **{int(dq['n_steps'].sum()):,}**; samples: **{int(dq['n_samples'].sum()):,}**.")
    L.append(f"- Current sign convention verified: {dq['sign_check_D_steps_positive_raw'].mean():.0%} of steps labeled 'D' have positive raw current "
             "(NASA = discharge-positive). Pipeline converts to charge-positive.")
    L.append(f"- Temperature sentinels (~-4094 degC) masked: **{int(dq['temp_sentinel_samples'].sum()):,}** samples in "
             f"{int((dq['temp_sentinel_samples']>0).sum())} cells (" + ", ".join(f"{r.cell} {r.temp_sentinel_frac:.1%}" for r in dq[dq.temp_sentinel_samples>0].itertuples()) + ").")
    L.append(f"- Step comments disagreeing with measured current: **{int(dq['comment_label_mismatch_steps'].sum()):,}** steps; "
             f"{int(cs['ref_found_by_signature_not_comment'].sum())} reference discharges recovered by signature.")
    L.append(f"- Sampling intervals seen: 1, 10, 30, 60 s (varies by step type). Non-monotonic time samples: {int(dq['nonmonotonic_time_samples'].sum()):,}.")
    L.append(f"- Health checkpoints (1 A reference discharges): **{int(cs['n_checkpoints'].sum())}**; pulse-resistance tests: {int(cs['n_pulse_trains'].sum())} trains.\n")
    L.append(f"![soh]({Path(plots['soh']).relative_to(out_dir)})\n")
    L.append("## 2. Cohort view (matched age: 200 EFC)\n")
    L.append("| Part | Cohort | Loss at 200 EFC (%) | R growth (%) | dT/A^2 (degC/A^2) | Load RMS (A) | Ambient (degC) | Days to 200 EFC |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in ct.itertuples():
        L.append(f"| {r.part} | {r.label} | {r.loss_pct_at_200efc:.1f} | {r.r_growth_pct_at_200efc:.1f} | {r.dT_per_A2:.2f} | {r.i_rms_load_A:.2f} | {r.ambient_c:.1f} | {r.days_to_200efc:.0f} |")
    L.append(f"\nFleet median loss at 200 EFC: {cs['loss_pct_at_ref_efc'].median():.1f}% (range {cs['loss_pct_at_ref_efc'].min():.1f} to {cs['loss_pct_at_ref_efc'].max():.1f}%).\n")
    L.append("Variance explained (eta^2) by dimension, all 28 cells:\n")
    piv = sl[sl["scope"].str.startswith("all")].pivot(index="metric", columns="factor", values="eta_sq")
    L.append("| metric | " + " | ".join(piv.columns) + " |"); L.append("|---" * (len(piv.columns) + 1) + "|")
    for idx, r in piv.iterrows():
        L.append(f"| {idx} | " + " | ".join(f"{x:.2f}" for x in r.values) + " |")
    L.append(f"\n![slice]({Path(plots['slice']).relative_to(out_dir)})\n")
    L.append("## 3. Detection\n")
    L.append(f"- Alert threshold: robust z >= {thr} (fleet or cohort-peer); watch: >= {C.WATCH_Z_THRESHOLD}.")
    L.append(f"- Injected-fault validation (SYNTHETIC perturbation of real cells) at z = {thr}: capacity loss x1.5 detected "
             f"{v_at.loc['capacity loss x1.5','rate']:.0%}, R growth +30 pts {v_at.loc['R growth +30 pts','rate']:.0%}, "
             f"dT/A^2 x1.5 {v_at.loc['dT/A^2 x1.5','rate']:.0%}; real cells alerted at this threshold: {int(v_at.loc['none (real data)','detected'])}.")
    if iso is not None:
        L.append(f"- IsolationForest cross-check (top 10%): {', '.join(iso[iso.iforest_flag].cell)}.")
    L.append("\n| Cell | Metric | Value | Fleet z | Peer z | Side | Level | Pattern |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in sc[sc["level"].isin(["alert", "watch"])].sort_values(["level", "z_used"], ascending=[True, False]).itertuples():
        L.append(f"| {r.cell} | {r.metric} | {r.value:.2f} | {r.fleet_z:.1f} | {r.peer_z:.1f} | {r.side} | {r.level} | {r.pattern} |")
    L.append(f"\n![calib]({Path(plots['calib']).relative_to(out_dir)})\n")
    L.append("## 4. Findings (decision tree)\n")
    L.append("| # | Level | Scope | Branch | Probable cause | Confidence | Playbook |")
    L.append("|---|---|---|---|---|---|---|")
    for n, (f, p) in enumerate(zip(findings, playbooks), 1):
        L.append(f"| {n} | {f['level']} | {f['scope']} | {f['branch']} | {f['cause']} | {f['confidence']} | [{p.name}](playbooks/{p.name}) |")
    L.append("\n## 5. Impact (ILLUSTRATIVE: assumptions.py, scaled from lab cells)\n")
    L.append(f"- Worst cohort: {m['worst_cohort']}: {m['worst_loss_pct_200']:.1f}% loss at 200 EFC vs {m['baseline_loss_pct_200']:.1f}% for all other cells "
             f"(+{m['extra_loss_pct_per_efc']:.3f} points per EFC).")
    L.append(f"- Fade path, year 1: {scn.loc['base','fade_lost_mwh_yr1']:,.0f} MWh; ${scn.loc['low','fade_usd_yr1']/1e6:.1f}M / ${scn.loc['base','fade_usd_yr1']/1e6:.1f}M / ${scn.loc['high','fade_usd_yr1']/1e6:.1f}M (low/base/high).")
    L.append(f"- Sensor-dropout path: {scn.loc['base','sensor_lost_mwh_yr']:,.0f} MWh/yr; ${scn.loc['base','sensor_usd_yr']/1e3:.0f}k/yr base.")
    se = imp["sensitivity"]
    L.append(f"- Biggest drivers (one-at-a-time +/-50%): {', '.join(se['assumption'].head(3))}.\n")
    L.append("## 6. Limits\n")
    L.append("- Lab 18650 cells, 4 per group, no fault labels; findings are ranked hypotheses, not proofs.")
    L.append("- Capacity is measured at each group's test ambient, so 40C cells read slightly higher capacity.")
    L.append("- dT/A^2 still depends on the load profile (eta^2 for load = "
             f"{sl[(sl.scope.str.startswith('all'))&(sl.metric=='dT_per_A2')&(sl.factor=='load')]['eta_sq'].iloc[0]:.2f}): "
             "1-minute load steps never reach thermal steady state, so it is only comparable within a cohort.")
    p = out_dir / "REPORT.md"
    p.write_text("\n".join(L))
    return p


def run(out_dir: Path, findings=None, imp=None) -> dict:
    from . import impact as I
    out_dir = Path(out_dir)
    if findings is None:
        findings = json.loads((out_dir / "findings.json").read_text())
    else:
        from dataclasses import asdict
        findings = [asdict(f) if not isinstance(f, dict) else f for f in findings]
    imp = imp or I.run(out_dir)
    plots = make_plots(out_dir)
    pbs = write_playbooks(out_dir, findings, imp, plots)
    rep = write_report(out_dir, findings, imp, plots, pbs)
    return dict(report=rep, playbooks=pbs, plots=plots)
