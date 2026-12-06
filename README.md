# Battery Fleet Root Cause Analysis

Root-cause analysis pipeline for a lithium-ion cell fleet, built on the NASA PCoE Randomized Battery Usage Data Set.

![Python](https://img.shields.io/badge/python-3.10+-blue.svg)
![Data](https://img.shields.io/badge/data-NASA%20PCoE-0B3D91.svg)

## Headline finding

Cell RW1's internal resistance fell 17.06% with age (peer z of −7.4). Healthy aging makes resistance rise.

The decision tree reads this as a test-fixture or contact problem, not cell wear. The recommended action is to check the fixture and contacts before blaming or replacing the cell.

That alert is in [`data/results/REPORT.md`](data/results/REPORT.md) and [`data/results/playbooks/04_RW1_B1.md`](data/results/playbooks/04_RW1_B1.md) (branch `B1 resistance falls with age`).

## Key results

- **28 cells**, 77.7 million samples (77,700,820), 1.12 million steps (1,117,894).
- Median capacity fade is **16.3% at 200 equivalent full cycles**. The Part 7 cohort faded 22.0%, compared with 15.6% for the rest of the cells.
- Injected-fault recall at the alert threshold (robust z = 3) was **57% / 96% / 60%** for capacity, resistance and heating. Full table: [`data/results/injected_fault_validation.csv`](data/results/injected_fault_validation.csv).
- The run found **5,044,920 temperature sentinel** values and **1,478 label mismatches**.

**Illustrative cost model.** The dollar figures below are illustrative assumptions, not measured costs. The capacity-fade scenarios are $1.6M / $3.2M / $6.4M at $30 / $60 / $120 per MWh. The base total is $3,366,142 (`total_usd_yr1` on the `base` row of [`data/results/impact_scenarios.csv`](data/results/impact_scenarios.csv)). Assumptions live in [`code/assumptions.py`](code/assumptions.py).

## How it works

The pipeline ingests NASA lab cycling logs, scores each cell against its cohort, assigns a probable cause, and writes a field playbook.

1. **Ingest and quality** — parse the `.mat` logs into per-step tables; mask temperature sentinels; check label consistency and current-sign convention.
2. **Features** — capacity fade, state of health (SOH), equivalent full cycles (EFC), pulse resistance, and thermal signatures.
3. **Detect** — robust z / MAD scores versus the fleet and the cell's cohort, plus IsolationForest; calibrate the alert threshold with injected faults.
4. **Root cause** — a first-principles decision tree that separates capacity, resistance, heat and fixture causes, plus eta-squared slicing. The tree is documented in [`code/docs/decision_tree.md`](code/docs/decision_tree.md).
5. **Impact and report** — an illustrative cost model, a written report, plots, and one playbook per finding.

## Repository structure

```
code/     pipeline (fleetrca package, tests, download script, architecture)
data/     this run's outputs, parse checks, and notes on the raw NASA files
```

- [`code/README.md`](code/README.md) — module-level detail and extended results.
- [`data/README.md`](data/README.md) — raw-data download, checksums, and official NASA links.
- [`code/docs/architecture.png`](code/docs/architecture.png) — pipeline diagram.

## Quickstart

Clone the repo, then run these from the `code/` directory:

```bash
git clone https://github.com/aniketpatekar92/battery-fleet-root-cause-analysis.git
cd battery-fleet-root-cause-analysis/code
pip install -r requirements.txt
python -m fleetrca.cli run-all --data-dir ../rca-data      # downloads ~1.07 GB once, then ~90 s
python -m pytest -q                                         # 10 tests
# optional: pip install streamlit && streamlit run app.py
```

Stages can be run alone (`download`, `ingest`, `features`, `detect`, `diagnose`, `impact`, `report`); each reads and writes `results/`. `--parts 6,7` or `--cells RW21,RW22` restrict ingest for a quick run. `--data-dir ../rca-data` is relative to `code/`, so the raw download lands in `rca-data/` next to `code/`. That directory, along with generated step tables, is git-ignored.

## Results

Pulse resistance versus age. RW1 (black) starts high and falls toward the peer pack — the opposite of normal aging:

![1 A pulse resistance vs age, with RW1 highlighted](data/results/plots/r_pulse_trend.png)

Capacity fade of all 28 cells, compared at 200 EFC:

![Capacity fade of all 28 cells](data/results/plots/soh_vs_efc.png)

Resistance growth at 200 EFC. RW1 is the only cell with a large negative change, and is the sole alert:

![Pulse-resistance growth by cell at 200 EFC](data/results/plots/rgrowth_by_cell.png)

Capacity loss at 200 EFC, with the Part 7 (skew-low, room) cohort at the high end:

![Capacity loss by cell at 200 EFC](data/results/plots/loss_by_cell.png)

Additional plots, the run report, and 17 playbooks are under [`data/results/`](data/results/).

## Data source

The data was pulled from NASA: the NASA Prognostics Center of Excellence (PCoE) Randomized Battery Usage Data Set, NASA Ames (Bole, Kulkarni, Daigle, PHM Society 2014).

- Dataset catalog: https://data.nasa.gov/dataset/randomized-battery-usage-1-random-walk
- NASA PCoE Data Set Repository: https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/

The raw NASA zips (~1.07 GB) are not committed to this repository. Download them with `python -m fleetrca.cli download` or `bash code/scripts/download_data.sh` (see [data/README.md](data/README.md) for checksums, official per-file URLs, and a Google Drive mirror).

## Limitations

This analysis uses 28 lab 18650 cells (about 2 Ah each) from a NASA cycling study, not grid-scale energy-storage hardware. "Fleet" here means seven test groups of four cells. There are no fault labels, so findings are ranked hypotheses. Dollar figures come from `assumptions.py` and are illustrative, scaled from lab cells. Pulse resistance is a proxy (voltage step at the first sample of a 1 A pulse after a rest), so the pipeline compares growth, not absolute level. Capacity is measured at each group's test ambient.
