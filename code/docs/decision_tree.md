# Root-cause decision tree

```mermaid
flowchart TD
    A[Cell or cohort flagged<br/>robust z >= 2 watch, >= 3 alert] --> Q{Readings physically possible?<br/>labels match measured current?}
    Q -- no --> B0[B0 / B0b Instrumentation or logging<br/>fix the sensor or the labels, not the cell]
    Q -- yes --> R{Pulse resistance<br/>falls with age?}
    R -- yes --> B1[B1 Measurement path<br/>contact settling / fixture]
    R -- no --> H{Heat per A^2 up?}
    H -- yes, R up --> B2[B2 Aging impedance or<br/>connection resistance]
    H -- yes, R flat --> B3[B3 Thermal environment<br/>HVAC / ambient / heat path]
    H -- no --> C{Capacity loss up?}
    C -- yes, R up --> B5[B5 Impedance-driven aging<br/>SEI growth, loss of active material]
    C -- yes, R flat --> B4[B4 Loss of lithium inventory]
    C -- no, R up --> B6[B6 Early impedance rise / abrupt step]
    A --> P{Half or more of the cohort flagged?}
    P -- yes --> B7[B7 Operating condition of the cohort<br/>fix = policy, not part swap]
```

| Branch | Signal | Physics | Next field check |
|---|---|---|---|
| B0 | temperature outside -40..100 degC (e.g. -4094) | not a temperature: open thermistor / ADC code | connector, harness, DAQ sentinel |
| B0b | step comment disagrees with measured current | logging/metadata defect | classify steps by signals |
| B1 | pulse R falls with age, high initial R | aging never lowers R; contact resistance can settle | re-seat, torque, 4-wire check |
| B2 | R up and dT/A^2 up | Q = I^2 R: more R, more heat | IR scan, joint torque |
| B3 | dT/A^2 up, R flat | same heat, worse path to ambient | HVAC, airflow, sensor mount |
| B4 | capacity down, R flat | cyclable lithium consumed (LLI) | duty, SOC and temperature history |
| B5 | capacity down, R up | SEI growth / loss of active material | trend R at fixed SOC/temp |
| B6 | R up, capacity normal | power fade precedes energy fade | re-test; abrupt step = connection |
| B7 | >= half of cohort flagged | shared operating condition | duty-cycle comparison, A/B policy |

Limits: rules-based triage on lab cells; no teardown or impedance spectroscopy; ranked hypotheses, not proof.
