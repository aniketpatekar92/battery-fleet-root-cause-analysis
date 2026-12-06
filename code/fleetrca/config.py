"""Static configuration: dataset metadata, thresholds and paths.

Dollar / site assumptions live in ../assumptions.py (kept separate on purpose so
they are easy to find and replace).
"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT.parent / "rca-data"  # raw zips + unzipped .mat (kept outside the repo)
DEFAULT_OUT_DIR = PROJECT_ROOT / "results"

# NASA PCoE Randomized Battery Usage Data Set (Bole, Kulkarni, Daigle).
# URLs verified via the data.nasa.gov catalog API on 2026-12-03.
NASA_BASE_URL = "https://data.nasa.gov/docs/legacy/ames"
PARTS = {
    1: dict(zip="1.Battery_Uniform_Distribution_Charge_Discharge_DataSet_2Post.zip",
            folder="Battery_Uniform_Distribution_Charge_Discharge_DataSet_2Post",
            cells=["RW9", "RW10", "RW11", "RW12"], ambient="room", load="uniform",
            charge="random-walk charge", label="P1 RW charge+discharge, room"),
    2: dict(zip="2.Battery_Uniform_Distribution_Discharge_Room_Temp_DataSet_2Post.zip",
            folder="Battery_Uniform_Distribution_Discharge_Room_Temp_DataSet_2Post",
            cells=["RW3", "RW4", "RW5", "RW6"], ambient="room", load="uniform",
            charge="CC-CV", label="P2 uniform RW discharge, room"),
    3: dict(zip="3.Battery_Uniform_Distribution_Variable_Charge_Room_Temp_DataSet_2Post.zip",
            folder="Battery_Uniform_Distribution_Variable_Charge_Room_Temp_DataSet_2Post",
            cells=["RW1", "RW2", "RW7", "RW8"], ambient="room", load="uniform",
            charge="variable partial", label="P3 uniform RW, variable recharge, room"),
    4: dict(zip="4.RW_Skewed_High_40C_DataSet_2Post.zip",
            folder="RW_Skewed_High_40C_DataSet_2Post",
            cells=["RW25", "RW26", "RW27", "RW28"], ambient="40C", load="skew-high",
            charge="CC-CV", label="P4 skew-high, 40C"),
    5: dict(zip="5.RW_Skewed_High_Room_Temp_DataSet_2Post.zip",
            folder="RW_Skewed_High_Room_Temp_DataSet_2Post",
            cells=["RW17", "RW18", "RW19", "RW20"], ambient="room", load="skew-high",
            charge="CC-CV", label="P5 skew-high, room"),
    6: dict(zip="6.RW_Skewed_Low_40C_DataSet_2Post.zip",
            folder="RW_Skewed_Low_40C_DataSet_2Post",
            cells=["RW21", "RW22", "RW23", "RW24"], ambient="40C", load="skew-low",
            charge="CC-CV", label="P6 skew-low, 40C"),
    7: dict(zip="7.RW_Skewed_Low_Room_Temp_DataSet_2Post.zip",
            folder="RW_Skewed_Low_Room_Temp_DataSet_2Post",
            cells=["RW13", "RW14", "RW15", "RW16"], ambient="room", load="skew-low",
            charge="CC-CV", label="P7 skew-low, room"),
}
CELL_TO_PART = {c: p for p, meta in PARTS.items() for c in meta["cells"]}

# --- Units / conventions -------------------------------------------------------
# NASA files are DISCHARGE-POSITIVE (verified: 'D' steps have positive mean current).
# The pipeline converts everything to CHARGE-POSITIVE (current into the cell > 0).
RAW_SIGN_IS_DISCHARGE_POSITIVE = True

# --- Data-quality thresholds -------------------------------------------------------
TEMP_VALID_RANGE_C = (-40.0, 100.0)     # outside -> masked (NaN); ~-4094 C sentinels land here
VOLT_VALID_RANGE_V = (2.0, 4.5)
CURRENT_ABS_MAX_A = 6.0
REST_CURRENT_A = 0.01                   # |I| below this = rest
GAP_FACTOR = 3.0                        # intra-step gap > GAP_FACTOR * median dt
INTER_STEP_GAP_S = 120.0                # gap between consecutive steps worth reporting

# --- Reference-test signatures (detected from measured signals, not only comments) ----
REF_DISCHARGE_CURRENT_A = 1.0           # all 7 parts use a 1 A reference discharge (measured)
REF_CURRENT_TOL_A = 0.1
REF_MIN_DURATION_S = 3000.0
PULSE_CURRENT_A = 1.0
PULSE_DURATION_S = (500.0, 700.0)
PULSE_PRE_REST_MIN_S = 900.0

# --- Detection thresholds (calibrate: see detect.py) ------------------------------
ROBUST_Z_THRESHOLD = 3.0           # calibrated with injected faults (results/injected_fault_validation.csv)
WATCH_Z_THRESHOLD = 2.0            # 'watch list' tier: investigate, do not page anyone
PEER_DEVIATION_THRESHOLD = 0.30         # 30% from the median of the other cells in its group
COHORT_SHARE_FOR_PATTERN = 0.5          # >= half of a group flagged same direction -> cohort pattern

# Age axis for cohort comparisons: compare every cell at the same equivalent full cycles (EFC).
# 200 EFC is the largest round number every one of the 28 cells reaches (min max-EFC = 210.9, RW26).
REF_EFC = 200.0
