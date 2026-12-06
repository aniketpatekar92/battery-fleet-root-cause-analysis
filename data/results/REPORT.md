# Battery fleet root-cause report (auto-generated)

Generated 2026-12-03 21:15. Data: NASA PCoE Randomized Battery Usage Data Set (Bole, Kulkarni, Daigle), all 7 parts. **Lab 18650 cells, not Megapack; a proxy for fleet data.**

## 1. Data ingested and quality

- Cells: **28** in 7 test groups; steps: **1,117,894**; samples: **77,700,820**.
- Current sign convention verified: 100% of steps labeled 'D' have positive raw current (NASA = discharge-positive). Pipeline converts to charge-positive.
- Temperature sentinels (~-4094 degC) masked: **5,044,920** samples in 3 cells (RW2 90.6%, RW3 73.4%, RW18 16.7%).
- Step comments disagreeing with measured current: **1,478** steps; 3 reference discharges recovered by signature.
- Sampling intervals seen: 1, 10, 30, 60 s (varies by step type). Non-monotonic time samples: 10,817.
- Health checkpoints (1 A reference discharges): **937**; pulse-resistance tests: 500 trains.

![soh](plots/soh_vs_efc.png)

## 2. Cohort view (matched age: 200 EFC)

| Part | Cohort | Loss at 200 EFC (%) | R growth (%) | dT/A^2 (degC/A^2) | Load RMS (A) | Ambient (degC) | Days to 200 EFC |
|---|---|---|---|---|---|---|---|
| 1 | P1 RW charge+discharge, room | 9.9 | 6.1 | 1.89 | 1.77 | 24.0 | 19 |
| 2 | P2 uniform RW discharge, room | 17.6 | 7.4 | 1.19 | 2.35 | 21.6 | 46 |
| 3 | P3 uniform RW, variable recharge, room | 16.7 | 7.6 | 1.19 | 2.27 | 30.3 | 35 |
| 4 | P4 skew-high, 40C | 14.7 | 5.7 | 0.57 | 3.55 | 39.2 | 67 |
| 5 | P5 skew-high, room | 16.2 | 13.5 | 0.30 | 3.45 | 20.2 | 54 |
| 6 | P6 skew-low, 40C | 15.1 | 5.8 | 1.16 | 2.22 | 38.8 | 50 |
| 7 | P7 skew-low, room | 22.0 | 15.7 | 0.97 | 2.14 | 20.0 | 59 |

Fleet median loss at 200 EFC: 16.3% (range 7.6 to 23.5%).

Variance explained (eta^2) by dimension, all 28 cells:

| metric | ambient | charge | load | part |
|---|---|---|---|---|
| dT_per_A2 | 0.07 | 0.60 | 0.73 | 0.97 |
| loss_pct_at_ref_efc | 0.02 | 0.46 | 0.15 | 0.71 |
| r_growth_pct_at_ref_efc | 0.02 | 0.10 | 0.14 | 0.34 |

![slice](plots/slicing_eta2.png)

## 3. Detection

- Alert threshold: robust z >= 3.0 (fleet or cohort-peer); watch: >= 2.0.
- Injected-fault validation (SYNTHETIC perturbation of real cells) at z = 3.0: capacity loss x1.5 detected 57%, R growth +30 pts 96%, dT/A^2 x1.5 60%; real cells alerted at this threshold: 1.
- IsolationForest cross-check (top 10%): RW1, RW12, RW11.

| Cell | Metric | Value | Fleet z | Peer z | Side | Level | Pattern |
|---|---|---|---|---|---|---|---|
| RW1 | resistance_growth | -17.06 | -5.8 | -7.4 | low | alert | one-off (vs own cohort) |
| RW7 | resistance_growth | 16.83 | 2.4 | 2.9 | high | watch | one-off (vs own cohort) |
| RW15 | resistance_growth | 18.65 | 2.8 | 1.2 | high | watch | cohort pattern |
| RW26 | resistance_growth | 14.24 | 1.8 | 2.8 | high | watch | one-off (vs own cohort) |
| RW19 | resistance_growth | 17.78 | 2.6 | 1.5 | high | watch | one-off (vs fleet) |
| RW15 | capacity_loss | 23.47 | 2.6 | 0.7 | high | watch | cohort pattern |
| RW8 | capacity_loss | 22.20 | 2.1 | 2.5 | high | watch | one-off (vs own cohort) |
| RW18 | resistance_growth | 5.73 | -0.3 | -2.5 | low | watch | one-off (vs own cohort) |
| RW6 | resistance_growth | -0.38 | -1.7 | -2.4 | low | watch | one-off (vs own cohort) |
| RW14 | resistance_growth | 16.81 | 2.4 | 0.7 | high | watch | cohort pattern |
| RW16 | capacity_loss | 22.17 | 2.1 | 0.1 | high | watch | cohort pattern |

![calib](plots/threshold_calibration.png)

## 4. Findings (decision tree)

| # | Level | Scope | Branch | Probable cause | Confidence | Playbook |
|---|---|---|---|---|---|---|
| 1 | alert | RW18 | B0 impossible readings -> instrumentation | Temperature channel dropout: logger writes a ~-4094 degC sentinel (likely an open thermistor / ADC full-scale code) | high | [01_RW18_B0.md](playbooks/01_RW18_B0.md) |
| 2 | alert | RW2 | B0 impossible readings -> instrumentation | Temperature channel dropout: logger writes a ~-4094 degC sentinel (likely an open thermistor / ADC full-scale code) | high | [02_RW2_B0.md](playbooks/02_RW2_B0.md) |
| 3 | alert | RW3 | B0 impossible readings -> instrumentation | Temperature channel dropout: logger writes a ~-4094 degC sentinel (likely an open thermistor / ADC full-scale code) | high | [03_RW3_B0.md](playbooks/03_RW3_B0.md) |
| 4 | alert | RW1 | B1 resistance falls with age | Measurement path, not cell aging: elevated initial contact/connection resistance that settled | medium | [04_RW1_B1.md](playbooks/04_RW1_B1.md) |
| 5 | watch | P7 skew-low, room | B7 cohort pattern -> operating condition | Shared operating condition of this cohort drives faster fade (usage/duty, not a defective cell) | medium | [05_P7_skew-low_room_B7.md](playbooks/05_P7_skew-low_room_B7.md) |
| 6 | watch | RW14 | B6 resistance up, capacity normal | Early impedance rise (power fade precedes energy fade) | low | [06_RW14_B6.md](playbooks/06_RW14_B6.md) |
| 7 | watch | RW15 | B5 capacity loss + resistance growth | Impedance-driven aging (SEI growth / loss of active material) | medium | [07_RW15_B5.md](playbooks/07_RW15_B5.md) |
| 8 | watch | RW16 | B4 capacity loss, resistance flat | Loss of lithium inventory (side reactions consuming cyclable lithium) | medium | [08_RW16_B4.md](playbooks/08_RW16_B4.md) |
| 9 | watch | RW18 | B1 resistance falls with age | Measurement drift in the resistance path (contact, fixture or test temperature) | low | [09_RW18_B1.md](playbooks/09_RW18_B1.md) |
| 10 | watch | RW19 | B6 resistance up, capacity normal | Early impedance rise (power fade precedes energy fade); abrupt step suggests connection | low | [10_RW19_B6.md](playbooks/10_RW19_B6.md) |
| 11 | watch | RW26 | B6 resistance up, capacity normal | Early impedance rise (power fade precedes energy fade) | low | [11_RW26_B6.md](playbooks/11_RW26_B6.md) |
| 12 | watch | RW6 | B1 resistance falls with age | Measurement path, not cell aging: elevated initial contact/connection resistance that settled | medium | [12_RW6_B1.md](playbooks/12_RW6_B1.md) |
| 13 | watch | RW7 | B6 resistance up, capacity normal | Early impedance rise (power fade precedes energy fade); abrupt step suggests connection | low | [13_RW7_B6.md](playbooks/13_RW7_B6.md) |
| 14 | watch | RW8 | B4 capacity loss, resistance flat | Loss of lithium inventory (side reactions consuming cyclable lithium) | medium | [14_RW8_B4.md](playbooks/14_RW8_B4.md) |
| 15 | info | RW17 | B0b labels disagree with measurement | Step comments are misaligned with the measured current (logging/metadata defect) | high | [15_RW17_B0b.md](playbooks/15_RW17_B0b.md) |
| 16 | info | RW18 | B0b labels disagree with measurement | Step comments are misaligned with the measured current (logging/metadata defect) | high | [16_RW18_B0b.md](playbooks/16_RW18_B0b.md) |
| 17 | info | RW19 | B0b labels disagree with measurement | Step comments are misaligned with the measured current (logging/metadata defect) | high | [17_RW19_B0b.md](playbooks/17_RW19_B0b.md) |

## 5. Impact (ILLUSTRATIVE: assumptions.py, scaled from lab cells)

- Worst cohort: P7 skew-low, room: 22.0% loss at 200 EFC vs 15.6% for all other cells (+0.032 points per EFC).
- Fade path, year 1: 53,424 MWh; $1.6M / $3.2M / $6.4M (low/base/high).
- Sensor-dropout path: 2,679 MWh/yr; $161k/yr base.
- Biggest drivers (one-at-a-time +/-50%): efc_per_year, num_sites, value_usd_per_mwh.

## 6. Limits

- Lab 18650 cells, 4 per group, no fault labels; findings are ranked hypotheses, not proofs.
- Capacity is measured at each group's test ambient, so 40C cells read slightly higher capacity.
- dT/A^2 still depends on the load profile (eta^2 for load = 0.73): 1-minute load steps never reach thermal steady state, so it is only comparable within a cohort.