"""Build a tiny synthetic NASA-format .mat file (SYNTHETIC test fixture) and ingest it."""
import numpy as np
import pandas as pd
import pytest

sio = pytest.importorskip("scipy.io")
from fleetrca import ingest, features  # noqa: E402


def _step(comment, typ, dur, dt, i_raw, v0, v1, temp=25.0, t0=0.0, sentinel=False):
    rt = np.arange(0, dur + dt / 2, dt, dtype=float)
    v = np.linspace(v0, v1, rt.size)
    T = np.full(rt.size, temp)
    if sentinel:
        T[::2] = -4094.1
    return dict(comment=comment, type=typ, time=t0 + rt, relativeTime=rt, voltage=v,
                current=np.full(rt.size, i_raw), temperature=T, date="14-Nov-2014 17:12:02")


def make_mat(path):
    steps, t = [], 0.0
    seq = [("reference charge", "C", 3600, 60, -1.0, 3.7, 4.2, False),
           ("rest prior reference discharge", "R", 300, 60, 0.0, 4.2, 4.2, False),
           ("reference discharge", "D", 3600, 30, 1.0, 4.15, 3.2, False),
           ("rest post reference discharge", "R", 1800, 60, 0.0, 3.3, 3.4, True),
           ("pulsed load (rest)", "R", 1200, 10, 0.0, 4.19, 4.19, False),
           ("pulsed load (discharge)", "D", 600, 1, 1.0, 4.09, 4.05, False)]
    for c, ty, dur, dt, i, v0, v1, sen in seq:
        steps.append(_step(c, ty, dur, dt, i, v0, v1, t0=t, sentinel=sen)); t += dur + 1
    dtype = [(k, object) for k in steps[0]]
    arr = np.empty((1, len(steps)), dtype=dtype)
    for j, s in enumerate(steps):
        for k in s:
            arr[0, j][k] = s[k]
    sio.savemat(path, {"data": {"procedure": "synthetic", "description": "test", "step": arr}})


def test_ingest_cell_on_synthetic_mat(tmp_path):
    p = tmp_path / "RW21.mat"
    make_mat(p)
    q = ingest.ingest_cell("RW21", p, tmp_path / "out")
    steps = pd.read_csv(tmp_path / "out" / "steps" / "RW21.csv.gz")
    ref = steps[steps["comment"] == "reference discharge"].iloc[0]
    assert ref["kind"] == "D" and ref["i_mean"] < 0            # charge-positive convention
    assert ref["ah"] == pytest.approx(-1.0, rel=0.01)         # 1 A for 1 h
    assert q["temp_sentinel_samples"] > 0                      # sentinel counted
    assert q["sign_check_D_steps_positive_raw"] == 1.0
    cp, tr, summ = features.cell_features(steps)
    assert summ["n_checkpoints"] == 1 and cp["cap_ah"].iloc[0] == pytest.approx(1.0, rel=0.01)
    assert len(tr) == 1 and tr["r_first_mohm"].iloc[0] == pytest.approx(100.0, rel=0.02)  # (4.19-4.09)/1 A
