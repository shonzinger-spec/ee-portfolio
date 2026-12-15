# Simulation model and software boundaries

## Synthetic plant and observation

The model uses normalized arbitrary units (AU) throughout. A central state receives a bounded normalized command and exchanges with a peripheral state; a third effect-site state follows the central state with a first-order lag. An illustrative Hill curve maps effect-site AU to a bounded BIS-like index. The equations are intentionally generic and parameterized; none of the rates, concentrations, or command units are clinical propofol values or fitted to real patients.

The monitor applies a fixed delay and seeded Gaussian noise. Scenarios can mark intervals invalid to emulate a monitor dropout. The controller uses a PI rule and a slew-limited normalized command. Independent safety supervision tracks monitor freshness and cumulative abstract input. A stale/invalid monitor or cumulative-input limit forces command to zero and latches the state for the remainder of the run. Integrator clamping prevents continued PI windup while the command saturates.

## Software decomposition

1. **Synthetic plant**: PK-like central/peripheral/effect-site states and PD surrogate.
2. **Observation**: delayed/noisy monitor value and signal-validity flag.
3. **Controller**: target-error PI and bounded/slew-limited command.
4. **Safety supervisor**: watchdog, cumulative normalized-input limit, latched zero-command state.
5. **Evidence/export**: deterministic scenario output, event labels, tests, and traces.

This is a teaching decomposition only. It is not a safety architecture for a medical device, not an implementation of IEC 62304 or ISO 14971 requirements, and has no independent hardware interlock.
