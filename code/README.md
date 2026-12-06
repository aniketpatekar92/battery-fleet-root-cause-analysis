# Battery fleet root-cause pipeline (NASA lab data)

I built this to practice the workflow of a battery-fleet performance engineer: ingest raw cycling logs, find the cells that behave differently from their peers, reason from first principles to a probable root cause, put a (clearly assumed) dollar value on it, and auto-generate the playbook that field service would actually use.

> **Honest scope.** The data is 28 lab 18650 cells from NASA Ames (about 2 Ah each), not Megapack or utility-scale hardware. "Fleet" here means 7 test groups of 4 cells. There are no fault labels, so findings are ranked hypotheses. Dollar figures come from `assumptions.py` and are illustrative, scaled from lab cells.

## Problem

When an energy-storage asset underperforms, the questions are always the same: *which units, since when, is it one unit or a pattern, what is physically going on, what does it cost, and what exactly should each team do?* I wanted one command that answers those from raw logs.

## Architecture

```mermaid
flowchart LR
    D[NASA .mat logs<br/>7 parts, 28 cells, 77.7M samples] --> I[ingest.py + quality.py<br/>per-step tables, sign fix,<br/>sentinel masking, label checks]
    I --> F[features.py<br/>capacity, SOH, EFC, pulse R,<br/>dT per A^2, efficiency]
    F --> X[detect.py<br/>robust z vs fleet and cohort,<br/>one-off vs cohort pattern,<br/>IsolationForest, injected faults]
    X --> R[rootcause.py<br/>first-principles decision tree,<br/>dimension slicing]
    R --> M[impact.py + assumptions.py<br/>MWh and $ low/base/high,<br/>sensitivity]
    M --> P[report.py<br/>REPORT.md, playbooks, plots]
    P --> U[cli.py / app.py<br/>one command, optional dashboard]
```

## How to run

```bash
pip install -r requirements.txt
python -m fleetrca.cli run-all --data-dir ../rca-data      # downloads ~1.07 GB once, then ~90 s
python -m pytest -q                                         # 10 tests
# optional: pip install streamlit && streamlit run app.py
```

Stages can be run alone (`download`, `ingest`, `features`, `detect`, `diagnose`, `impact`, `report`); each reads and writes `results/`. `--parts 6,7` or `--cells RW21,RW22` restrict ingest for a quick run. Raw data stays outside the repo (`../rca-data`, git-ignored).

## Data source

NASA PCoE **Randomized Battery Usage Data Set** (B. Bole, C. Kulkarni, M. Daigle), 7 parts on [data.nasa.gov](https://data.nasa.gov/dataset/randomized-battery-usage-1-random-walk), listed as item 11 on the [NASA PCoE Data Set Repository](https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/). Free, no registration; US government work. Cite: Bole, Kulkarni, Daigle, PHM Society Annual Conference 2014. Download: `scripts/download_data.sh` or `python -m fleetrca.cli download` (both retry; first attempts sometimes time out).

| Part | Cells | Profile | Ambient |
|---|---|---|---|
| 1 | RW9-12 | random-walk charge and discharge | room |
| 2 | RW3-6 | uniform random-walk discharge, CC-CV charge | room |
| 3 | RW1, 2, 7, 8 | uniform random-walk discharge, variable recharge | room |
| 4 | RW25-28 | skewed-high discharge currents | 40 C |
| 5 | RW17-20 | skewed-high | room |
| 6 | RW21-24 | skewed-low | 40 C |
| 7 | RW13-16 | skewed-low | room |

## Results (from my run on all 28 cells, 2026-12-03)

**Data quality (what the raw logs actually contained)**
- 1,117,894 steps and 77,700,820 samples ingested in about 61 s (3 worker processes); the full pipeline runs in about 87 s.
- Temperature sentinels of about -4094 degC in 3 cells: RW2 (90.6% of samples), RW3 (73.4%), RW18 (16.7%); 5,044,920 samples masked. Thermal metrics are disabled for those cells instead of silently producing nonsense.
- 1,478 steps whose comment disagrees with the measured current, almost all in RW17 (444), RW18 (528) and RW19 (495). Three reference discharges were only found because I detect reference tests by their signal signature (1 A, full 4.2 V to 3.2 V discharge, at least 50 min), not by the comment.
- Current is discharge-positive in all 28 files (100% of 'D' steps); I convert to charge-positive once, in one function, with a test.
- Sampling interval varies by step type (1, 10, 30 and 60 s); 10,817 non-monotonic time samples. Capacity is integrated over each step's own time vector.

**Health and cohorts (matched age = 200 equivalent full cycles)**
- 937 reference-capacity checkpoints and 500 pulse-resistance test trains.
- Fleet median capacity loss at 200 EFC: 16.3% (range 7.6% to 23.5%).
- Worst cohort: part 7 (skew-low, room) at 22.0% vs 15.6% for all other cells. Best: part 1 (random-walk charge and discharge) at 9.9%.
- Slicing (share of variance, eta squared, 28 cells): charge mode explains 0.46 of capacity-loss variance, load shape 0.15, ambient 0.02. In the clean 2x2 design (parts 4-7) the room-temperature cells lost more per EFC than the 40 C cells (17.5% vs 14.8%) and grew more resistance (room cohorts +13.5% and +15.7% vs +5.7% and +5.8% at 40 C).

**Detection and root cause**
- Alert threshold robust z = 3, chosen with injected faults (synthetic perturbations of real cells): recall 57% for a x1.5 capacity loss, 96% for +30 points of resistance growth, 60% for x1.5 heat per A^2, with 1 real cell alerted. At z = 2 recall rises to 82/96/76% but 10 real cells alert.
- 1 alert, 10 watch items, 17 findings (each with an auto-generated playbook).
- Alert: **RW1 pulse resistance fell 17.1%** by 200 EFC while every peer rose (peer z = -7.4). Its first tests read about 129 mOhm vs a 94.6 mOhm peer median and settled to the peer level by about 190 EFC. Aging does not lower resistance, so the tree routes this to the measurement path (contact/fixture settling), not the cell. IsolationForest independently ranks RW1 as the most anomalous cell.
- Instrumentation findings for RW2, RW3, RW18 (sensor sentinels) and logging findings for RW17-19 (labels).
- Cohort finding: part 7's faster fade is a shared operating-condition pattern (3 of 4 cells on the watch list), so the recommended fix is a policy A/B test, not a part swap.

**Impact (ILLUSTRATIVE, from `assumptions.py`)**
- Part 7's extra fade (+0.032 percentage points per EFC), applied to 10% of a 500-site, 100 MWh-per-site fleet at 1 EFC/day with a 0.5 lab-to-field scale factor: about 53,400 MWh of lost deliverable energy in year 1, **$1.6M / $3.2M / $6.4M** at $30 / $60 / $120 per MWh.
- Sensor dropouts (3 of 28 lab cells used as an event-rate proxy): about 2,680 MWh/yr, about $161k/yr base.
- Biggest drivers: cycles per year, fleet size and $/MWh.

See `results/REPORT.md`, `results/playbooks/` and `results/plots/`.

## Limitations / honest scope

- Lab 18650 cells (about 2 Ah), not Megapack; 4 cells per group; no fault labels or site, firmware or HVAC metadata.
- Pulse resistance is a proxy (voltage step at the first sample of a 1 A pulse after a 20-minute rest at about 4.19 V); its absolute level differs by test group, so I compare growth, not level.
- Capacity is measured at each group's test ambient, so 40 C cells read slightly higher capacity.
- Heat per A^2 still depends on the load profile (eta squared 0.73 for load shape): 1-minute load steps never reach thermal steady state, so I only compare it within a cohort. A first-order thermal model is the next improvement.
- Injected-fault recall is measured on synthetic perturbations of real cells and is only as good as the fault shapes I chose.
- Dollar figures are illustrative; none of the assumptions are real operator or customer numbers.

## What I would do at 500 sites

Parquet partitioned by site and date; incremental daily feature jobs on new partitions (SQL/Databricks window functions); cohort baselines by hardware revision, firmware, climate zone and age; alert dedupe per site and signature; shadow-mode rollout with field-service review; every closed case updates the playbook and the thresholds.
