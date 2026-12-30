# Educational hazard analysis (not an ISO 14971 risk file)

| Hazard | Software action in this template | Verification | Important residual risk |
| --- | --- | --- | --- |
| Bubble or leak indication | Immediate latched safe state: motor off, clamp closed, alarm latched | `test_every_unsafe_input_trips_in_the_same_step` | Sensor, wiring, driver, clamp, and alarm failures are not modeled |
| Pressure outside abstract bounds | Immediate safe state | `test_every_unsafe_input_trips_in_the_same_step` | Bounds are arbitrary ADC counts, not clinically validated limits |
| Redundant pressure channels disagree | Immediate safe state | same test group | No sensor accuracy, common-cause failure, or calibration model |
| Sensor invalid/stale or external watchdog unhealthy | Immediate safe state | same test group | Host call scheduling and physical watchdog response are not measured |
| Control task misses deadline | Trip on next step when configured timeout is exceeded | `test_missed_task_trips_across_tick_wrap`; 31 ms simulated missed-task interval | No MCU, interrupt, RTOS, WCET, or actuation delay evidence |
| Reset while unsafe or run requested | Remain latched; reset only after a new press, stable healthy frames and stopped request | `test_fault_reset_requires_stable_safe_inputs` | Reset authority, operator workflow, and human factors are absent |
| Run switch left on at power-up or after a fault | Pump stays idle until the request is released and made again | `test_run_needs_a_new_request` | A switch wired or stuck off then on is not distinguished from an operator |
| Sensor repeats an old value with a fresh age | None | None | **Unmitigated.** Needs sensor-level diagnostics |

This small table does not define severity/probability classes, acceptable residual risk, a risk-benefit decision, production lifecycle controls, clinical evidence, cybersecurity, or verification independence. It is not a claim of ISO 14971 compliance.
