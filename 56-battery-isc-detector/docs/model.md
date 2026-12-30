# Model and interpretation

## Synthetic plant

The fixture contains 12 simulated cells. Each has a seeded capacity mismatch, a healthy self-discharge resistance, simple linear OCV/SOC behavior, constant series resistance, a first-order polarization term, and one lumped thermal state. A small current pulse repeats every 30 minutes to excite capacity estimation. One selected cell's equivalent self-discharge resistance changes at the configured injection time. No measured data is bundled.

## EKF and alarm

Each cell has an independent augmented EKF state `[SOC, capacity_Ah, leakage_conductance_S, core_temperature_C, polarization_voltage_V]`, with `leakage_conductance = 1 / equivalent_self_discharge_resistance`. The nonlinear state step coulomb-counts both applied current and estimated leakage current, advances lumped temperature and polarization, propagates the Jacobian/covariance, and updates from noisy cell-voltage and temperature telemetry. Capacity and conductance have small random-walk process noise. The exported resistance estimate is the reciprocal of the bounded conductance estimate.

The detector reports an ISC-like structural deviation only when two things hold for five samples. Estimated conductance must be above an absolute floor and four times the peer median. The cell must also have lost at least 20 mV more than its peers after removing the voltage change explained by the delivered charge and its own capacity. Without that correction a large cell hides a leak and a small one exaggerates it. The capacity used is the estimate from four hours earlier, because a new leak also disturbs the current estimate. Alarms latch.

The conductance floor corresponds to 2000 Ω, but the voltage condition is what limits sensitivity: a weak short needs a long time to lose 20 mV. Capacity deviation from the fleet median is recorded for review and does not itself trigger the alarm. The injected conductance step is known to the generator, and detection occurs after it.

## Missing and failed sensors

A missing or implausible reading is skipped and the filter predicts through it. Ten in a row, or ten identical voltage readings, are reported as a sensor fault, and that cell's voltage is not used while the fault lasts. A cell with a failed voltage sensor cannot be monitored; the summary lists it. Real measurements with coarse resolution can repeat while a cell rests, so the limit would need to suit the converter. Missing pack current is rejected as an error.

## Limits

The model omits electrochemical impedance, nonlinear OCV hysteresis, slow sensor drift (which can look like a leak), thermal gradients, cell-to-cell electrical coupling, realistic load schedules, and validated ISC physics. It does not simulate thermal runaway or establish warning lead time in real cells. An alarm is an investigation cue for the synthetic model only.
