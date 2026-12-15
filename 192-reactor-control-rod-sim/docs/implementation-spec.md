# Prompt 192 implementation spec

Build an educational normalized Python simulator coupling the six-group delayed-neutron point-kinetics equations, two lumped fuel/coolant temperature-deviation states, and a sampled discrete LQI power-target controller. A synthetic event at 3 s lowers the target from 1.0 pu to 0.8 pu. A rate-/travel-/step-quantized rod-position proxy actuates the model. Produce controlled and rod-held comparison metrics, CSV, JSON, plot, tests, and an explicit independent Opus-review handoff.

Out of scope: reactor-specific fuel/core parameters, spatial neutronics, xenon/burnup, detailed thermal hydraulics, electromagnetic drive physics, protection systems, safety analysis, plant operation, and validation against actual plant data.
