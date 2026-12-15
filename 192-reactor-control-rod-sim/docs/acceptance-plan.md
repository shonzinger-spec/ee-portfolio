# Prompt 192 acceptance and review checklist

- Six delayed-neutron fractions sum to beta; the nominal critical state and precursor derivatives balance.
- Feedback signs and units, target equilibrium, and normalized state-space scaling are documented.
- LQI gain is finite; stepper position honors quantization, rate, and travel constraints.
- Stiff integration stays finite for the load-rejection target step and produces repeatable results.
- Controlled flux settles into the configured tolerance; the rod-held comparison retains target error.
- CSV, JSON, and SVG outputs are emitted and include limitations.
- Opus independently checks the equations/data, equilibrium, feedback, LQI design, solver behavior, actuator proxy, metrics, and non-operational scope.
