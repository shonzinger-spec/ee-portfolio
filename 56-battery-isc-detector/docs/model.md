# Model and interpretation

## Synthetic plant

The fixture contains 12 simulated cells. Each has a seeded capacity mismatch, a healthy self-discharge resistance, simple linear OCV/SOC behavior, constant series resistance, a first-order polarization term, and one lumped thermal state. A small current pulse repeats every 20 minutes to excite capacity estimation. One selected cell's equivalent self-discharge resistance changes at the configured injection time. No measured data is bundled.

## EKF and alarm

Each cell has an independent augmented EKF state `[SOC, capacity_Ah, leakage_conductance_S, core_temperature_C, polarization_voltage_V]`, with `leakage_conductance = 1 / equivalent_self_discharge_resistance`. The nonlinear state step coulomb-counts both applied current and estimated leakage current, advances lumped temperature and polarization, propagates the Jacobian/covariance, and updates from noisy cell-voltage and temperature telemetry. Capacity and conductance have small random-walk process noise. The exported resistance estimate is the reciprocal of the bounded conductance estimate.

The detector reports an ISC-like structural deviation only when estimated conductance is both above an absolute floor and four times the peer median, while the cell's measured voltage has fallen at least 60 mV relative to its initial fleet-centered baseline. Both conditions must persist for five samples. Capacity deviation from the fleet median is separately recorded for review and does not itself trigger the ISC alarm. The CLI reports capacity error on healthy synthetic cells and delay from the known parameter injection; these are fixture checks, not real-world accuracy or warning-lead claims. The injected conductance step is known to the generator, and detection occurs after it.

## Limits

The model omits electrochemical impedance, nonlinear OCV hysteresis, sensor drift/correlation, thermal gradients, cell-to-cell electrical coupling, realistic load schedules, and validated ISC physics. It does not simulate thermal runaway or establish warning lead time in real cells. An alarm is an investigation cue for the synthetic model only.
