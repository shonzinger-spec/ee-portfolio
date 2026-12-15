# Opus review required — Prompt 66

Status: **pending independent review; not independently verified**.

Please independently verify:

- The flywheel kinetic-energy equation, power/efficiency sign, inertia/speed conversion, and lower-speed energy bound.
- The swing-equation dimensional scaling, mismatch sign, damping term, and frequency stability across the transfer sequence.
- Engine crank/run-up timing, generator phase integration, phase/frequency/voltage interlocks, breaker closure, and load dispatch.
- Run `python3 -m unittest discover -s tests -v`, `sh tests/negative_gate.sh`, and `python3 -m microgrid --out output --duration 12 --dt 0.001`; compare outputs with `docs/verification.log`.
- Challenge the assumption that generator electrical angle is initialized relative to the live bus at rated speed; determine whether this is suitable for the prompt or needs a more physical crank/run-up angle model.
- Confirm all metrics remain labeled illustrative, reduced-order simulation outputs, not real facility, safety, equipment-sizing, or compliance predictions.

Do not mark this as independently verified until the equations, interlocks, outputs, and stated model limits have been checked.
