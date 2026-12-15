# Educational hazard analysis (not an ISO 14971 risk file)

| Hazard | Software action in this template | Verification | Important residual risk |
| --- | --- | --- | --- |
| Bubble or leak indication | Immediate latched safe state: motor off, clamp closed, alarm latched | `test_bubble_and_leak_force_safe_outputs` | Sensor, wiring, driver, clamp, and alarm failures are not modeled |
| Pressure outside abstract bounds | Immediate safe state | `test_pressure_bounds_and_redundant_sensor_disagreement` | Bounds are arbitrary ADC counts, not clinically validated limits |
| Redundant pressure channels disagree | Immediate safe state | same test group | No sensor accuracy, common-cause failure, or calibration model |
| Sensor invalid/stale or external watchdog unhealthy | Immediate safe state | `test_sensor_invalid_stale_and_watchdog_faults` | Host call scheduling and physical watchdog response are not measured |
| Control task misses deadline | Trip on next step when configured timeout is exceeded | same test group; 41 ms simulated missed-task interval | No MCU, interrupt, RTOS, WCET, or actuation delay evidence |
| Reset while unsafe or run requested | Remain latched; reset only after stable healthy frames and stopped request | `test_fault_reset_requires_stable_safe_inputs` | Reset authority, operator workflow, and human factors are absent |

This small table does not define severity/probability classes, acceptable residual risk, a risk-benefit decision, production lifecycle controls, clinical evidence, cybersecurity, or verification independence. It is not a claim of ISO 14971 compliance.
