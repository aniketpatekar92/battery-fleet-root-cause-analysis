"""Data-quality checks: schema, physical sanity, gaps, dropouts, sign convention.

Philosophy: mask, never silently delete. Every masked sample is counted so the
report shows exactly how much of each cell's signal is trustworthy.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

REQUIRED_STEP_FIELDS = ("comment", "type", "time", "relativeTime", "voltage", "current", "temperature", "date")


def check_schema(step) -> list[str]:
    """Return a list of problems for one MATLAB step struct (empty list = OK)."""
    problems = []
    fields = getattr(step, "_fieldnames", [])
    for f in REQUIRED_STEP_FIELDS:
        if f not in fields:
            problems.append(f"missing field {f}")
    if not problems:
        n = {f: np.atleast_1d(getattr(step, f)).size for f in ("time", "relativeTime", "voltage", "current", "temperature")}
        if len(set(n.values())) != 1:
            problems.append(f"array length mismatch {n}")
    return problems


def mask_temperature(temp: np.ndarray) -> tuple[np.ndarray, int]:
    """Mask physically impossible temperatures (e.g. the ~-4094 C sentinel) as NaN."""
    t = np.asarray(temp, dtype=float).copy()
    lo, hi = C.TEMP_VALID_RANGE_C
    bad = ~np.isfinite(t) | (t < lo) | (t > hi)
    t[bad] = np.nan
    return t, int(bad.sum())


def normalize_current(current_raw: np.ndarray) -> np.ndarray:
    """Convert NASA discharge-positive current to charge-positive (into the cell > 0)."""
    i = np.asarray(current_raw, dtype=float)
    return -i if C.RAW_SIGN_IS_DISCHARGE_POSITIVE else i


def measured_kind(i_mean_chargepos: float) -> str:
    """Classify a step from the measured current, independent of its label."""
    if not np.isfinite(i_mean_chargepos) or abs(i_mean_chargepos) < C.REST_CURRENT_A:
        return "R"
    return "D" if i_mean_chargepos < 0 else "C"


def comment_kind(comment: str) -> str:
    """What the human-written step comment implies: R, D, C or ? (unknown)."""
    import re
    c = comment.lower()
    if "rest" in c:
        return "R"
    m_c = re.search(r"\bcharge\b", c)
    m_d = re.search(r"\bdischarge\b", c)
    if m_c and (not m_d or m_c.start() < m_d.start()):
        return "C"      # e.g. "charge (after random walk discharge)"
    if m_d:
        return "D"
    return "?"


def cell_quality_summary(steps: pd.DataFrame) -> dict:
    """Aggregate per-step quality columns into one row per cell."""
    s = steps
    n_samples = int(s["n"].sum())
    span = float(s["t_end"].max() - s["t_start"].min()) if len(s) else np.nan
    covered = float(s["duration_s"].clip(lower=0).sum())
    labelled_d = s[(s["type"] == "D") & (s["n"] >= 3)]
    sign_ok = float((labelled_d["i_mean_raw"] > 0).mean()) if len(labelled_d) else np.nan
    return dict(
        n_steps=len(s),
        n_samples=n_samples,
        temp_sentinel_samples=int(s["n_temp_masked"].sum()),
        temp_sentinel_frac=s["n_temp_masked"].sum() / max(n_samples, 1),
        steps_with_temp_sentinel=int((s["n_temp_masked"] > 0).sum()),
        volt_out_of_range_samples=int(s["n_v_oor"].sum()),
        current_out_of_range_samples=int(s["n_i_oor"].sum()),
        nonmonotonic_time_samples=int(s["n_nonmono"].sum()),
        intra_step_gaps=int(s["n_gaps"].sum()),
        type_label_mismatch_steps=int(s["type_mismatch"].sum()),
        comment_label_mismatch_steps=int(s["comment_mismatch"].sum()),
        single_sample_steps=int((s["n"] <= 1).sum()),
        inter_step_gaps=int((s["gap_before_s"] > C.INTER_STEP_GAP_S).sum()),
        inter_step_gap_hours=float(s.loc[s["gap_before_s"] > C.INTER_STEP_GAP_S, "gap_before_s"].sum() / 3600),
        time_coverage_frac=covered / span if span and span > 0 else np.nan,
        sign_check_D_steps_positive_raw=sign_ok,
        sampling_dt_values_s=",".join(str(x) for x in sorted(s.loc[s["n"] > 10, "dt_med"].round(0).value_counts().head(4).index)),
    )
