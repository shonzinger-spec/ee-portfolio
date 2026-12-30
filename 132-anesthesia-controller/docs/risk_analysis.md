# Educational hazard analysis (not an ISO 14971 risk file)

ISO 14971 describes a full medical-device risk-management process. This compact table is a learning aid; it does not establish compliance, completeness, acceptable residual risk, or clinical safety.

| Hazard scenario | Potential harm in a real system | Toy control in this simulation | Evidence / gap |
| --- | --- | --- | --- |
| Monitor output becomes stale or invalid | Controller acts on missing or misleading feedback | Watchdog timer latches and sets normalized command to zero | `test_stale_monitor_latches_and_stops_command`; does not validate real monitor diagnostics |
| Readings keep arriving but are old | Controller acts on the past and overshoots | Age counts from the time of measurement | `test_delayed_monitor_is_stale_even_though_readings_keep_arriving` |
| Reading freezes at one value | Command keeps rising | Exact repeats of a noisy reading latch zero command | `test_frozen_monitor_latches_before_the_index_falls_far`; a smoothed or rounded real signal needs another method |
| Response goes far below target | Excess effect | Low-index limit latches zero command | `test_low_index_latches_and_stops_the_command`; the limit is arbitrary |
| **Zero command after a latch** | The effect wears off and a real patient could wake | None. The index returns to about 98 in the dropout case | **Unmitigated.** Stopping is not a safe state on its own; a real system needs an alarm and a clinician to take over |
| Controller output exceeds modeled range | Excess delivery | Hard command clamp and per-step slew bound | `test_actuator_upper_bound_holds_under_extreme_controller_demand`; units are arbitrary |
| Patient differs from nominal model | Poor tracking or over/under-response | Synthetic sensitivity variation case | Parameter sweep is not a population or clinical validation |
| Controller integral accumulates at saturation | Delayed recovery or runaway command | Conditional integrator update while command is saturated | PI simulation only; no proof under all parameter combinations |
| Software or hardware fault bypasses controller logic | Uncontrolled actuator behavior | No independent hardware mitigation is modeled | **Unmitigated** in this software example |

The residual risk is unknown. There is no clinical hazard severity/probability analysis, risk-benefit decision, usability evaluation, software lifecycle evidence, cybersecurity assessment, clinical study, quality system, or regulatory review.
