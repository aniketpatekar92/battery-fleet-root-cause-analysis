import numpy as np
import pandas as pd

from fleetrca import detect, rootcause, impact


def synthetic_features(seed=0):
    """SYNTHETIC cell-feature table: 7 groups x 4 cells with small noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for p in range(1, 8):
        for k in range(4):
            rows.append(dict(cell=f"RW{(p-1)*4+k+1}", part=p, loss_pct_at_ref_efc=16 + rng.normal(0, 1),
                             r_growth_pct_at_ref_efc=8 + rng.normal(0, 1), dT_per_A2=1 + rng.normal(0, 0.05),
                             temp_valid_frac=1.0, r_start_mohm=90 + rng.normal(0, 2), r_max_abs_step_pct=5.0,
                             r_max_abs_step_efc=100.0, ambient_c=22.0, i_rms_load=2.0,
                             ambient="room", load="uniform", charge="CC-CV", label=f"P{p}", days_at_ref_efc=50))
    return pd.DataFrame(rows)


def test_robust_z_ignores_the_outlier_it_hunts():
    x = pd.Series([1, 1.1, 0.9, 1.0, 10.0])
    z = detect.robust_z(x)
    assert z.iloc[-1] > 10 and abs(z.iloc[0]) < 2


def test_injected_one_off_and_cohort_pattern():
    cs = synthetic_features()
    cs.loc[cs.cell == "RW5", "r_growth_pct_at_ref_efc"] = 40          # one cell
    cs.loc[cs.part == 7, "loss_pct_at_ref_efc"] += 15                 # whole cohort
    sc = detect.score(cs)
    r = sc[(sc.cell == "RW5") & (sc.metric == "resistance_growth")].iloc[0]
    assert r.level == "alert" and r.pattern.startswith("one-off")
    p7 = sc[(sc.part == 7) & (sc.metric == "capacity_loss")]
    assert (p7.pattern == "cohort pattern").all()


def test_thermal_metric_skipped_when_sensor_invalid():
    cs = synthetic_features()
    cs.loc[0, "temp_valid_frac"] = 0.1
    sc = detect.score(cs)
    assert sc[(sc.cell == "RW1") & (sc.metric == "thermal")].level.iloc[0] == "n/a"


def test_decision_tree_branches():
    cs = synthetic_features()
    cs.loc[cs.cell == "RW5", "r_growth_pct_at_ref_efc"] = -25           # resistance FALLS
    cs.loc[cs.cell == "RW5", "r_start_mohm"] = 140
    cs.loc[cs.cell == "RW9", "loss_pct_at_ref_efc"] = 30                # capacity only
    sc = detect.score(cs)
    f5 = rootcause.diagnose_cell("RW5", sc, cs)
    f9 = rootcause.diagnose_cell("RW9", sc, cs)
    assert f5[0].branch.startswith("B1") and "contact" in f5[0].cause
    assert any(f.branch.startswith("B4") for f in f9)


def test_impact_math_is_transparent():
    a = {k: dict(v) for k, v in impact.load_assumptions().items()}
    m = dict(extra_loss_pct_per_efc=0.1, sensor_fault_share=0.0)
    r = impact.compute(m, a)
    v = lambda k: a[k]["value"]
    frac = 0.1 / 100 * v("efc_per_year") * v("lab_to_field_fade_scale")
    expect = v("site_energy_mwh") * frac / 2 * v("efc_per_year") * v("num_sites") * v("affected_site_fraction")
    assert np.isclose(r["fade_lost_mwh_yr1"], expect)
    assert r["sensor_usd_yr"] == 0
