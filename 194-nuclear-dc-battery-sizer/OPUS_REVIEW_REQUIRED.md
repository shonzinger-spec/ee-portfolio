# Independent Opus review required — Prompt 194

Status: implementation and local verification complete; **not yet independently reviewed**.

Please independently inspect:

- The section-capacity/rate-factor formulation, treatment of step changes and short loads, Peukert proxy, units, and limiting-section selection.
- Aging, temperature, and margin factor application; candidate capacity rounding; and end-of-life/temperature usable-capacity calculation.
- Coulomb-counted SOC, OCV curve, polarization response, pack resistance, feeder drop, bus-capacitance update, and minimum-voltage check.
- Duty event timing, output summaries, transient energy/SOC consistency, and tests.
- Scope against IEEE 485-2020 and the separate Class 1E qualification standards. The method is an educational approximation; no standard compliance, plant-specific sizing, Class 1E qualification, safety analysis, or operational guidance is claimed.

Do not mark this independent review complete until equations, units, assumptions, and all scope statements have been checked.
