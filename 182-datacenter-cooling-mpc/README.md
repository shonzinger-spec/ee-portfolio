# Data-center predictive cooling controller

## In plain words

**Can a data center cool in advance of a busy period without wasting power?**

1. The simulation combines a workload forecast and outside conditions with a model of temperatures across 24 racks.
2. The controller compares possible fan speeds and water temperatures over the next several intervals. It applies the first decision and replans after the next measurement.
3. Compare electricity use with the baseline and check the warmest rack inlet. A lower power bill is useful only if the temperature constraint also holds.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#182)** · [View the plotting code](scripts/plot_results.py)

Rack colors compare predictive and baseline cooling power, with orange marking higher demand.

[![Predictive cooling · Predictive and Baseline · Time (h)](../docs/motion/182.gif)](https://shonzinger-spec.github.io/ee-portfolio/#182)

**Reading the results**

Compare facility power under the predictive and conservative strategies at the same hour. Then check the rack inlet temperature plots. A lower power trace is useful only when the corresponding temperature behavior is acceptable within the study.

## Implementation

This Python utility simulates a synthetic 24-rack, multi-megawatt data-center floor and applies a receding-horizon controller to chilled-water setpoint and air-handler fan speed. Each control step forecasts the same deterministic IT/ambient profile for several steps, screens candidate settings against a rack-inlet temperature limit, and chooses the lowest modeled facility-energy cost. A fixed cold-water/full-fan case provides a conservative comparison.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Cooling mpc](docs/img/cooling_mpc.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 cooling_mpc.py --out output/demo --hours 24 --step-minutes 10 --seed 7
```

The command writes `schedule.csv`, `summary.json`, and `cooling_schedule.svg`. The data and equipment curves are generated from synthetic deterministic profiles; no site meters or vendor chiller maps are included.

## Model and control

- IT load is synthesized across 24 racks from a daily workload profile, scheduled short bursts, per-rack variation, and a fixed random seed. IT electrical load is treated as heat at the rack level.
- Rack-inlet temperature follows a first-order thermal response to chilled-water setpoint, coil approach, airflow, rack load, and a recirculation fraction. Fan power follows a cubic speed proxy.
- A water-side economizer fraction rises with ambient-to-water temperature headroom. Remaining heat is served by a chiller whose COP uses a bounded Carnot-like temperature-lift proxy; pumps and fixed facility overhead are included.
- The controller evaluates the configured grid of chilled-water/fan settings over a short lookahead using predicted facility kWh. Settings that violate the configured rack-inlet limit anywhere in the horizon are rejected; a margin penalty discourages operation close to the limit.
- PUE is reported as facility energy divided by IT energy over the same simulation interval. This follows the energy-ratio definition described in The Green Grid's PUE paper.

The model is a small screening simulation, not an HVAC controls design. Real economizer operation depends on plant topology and climate; DOE describes water-side economizing as an integrated heat-exchanger arrangement that can bypass or unload chillers when outdoor conditions permit. The simplified ambient/headroom rule here does not model wet-bulb psychrometrics, cooling-tower water use, humidity, chiller part-load curves, rack CFD, containment, or thermal storage. See [DOE's federal data-center cooling-water efficiency guide](https://www.energy.gov/cmei/femp/cooling-water-efficiency-opportunities-federal-data-centers) and [The Green Grid PUE metric paper hosted by LBNL](https://datacenters.lbl.gov/sites/default/files/WP49-PUE%20A%20Comprehensive%20Examination%20of%20the%20Metric_v6.pdf).

## Limits

All savings and PUE outputs are synthetic and conditional on the example model and action grid. The controller is not site-calibrated, validated against a building-management system, or a recommendation for operating temperatures. It omits humidity and moisture limits, cooling redundancy, equipment faults, nonlinear chiller maps, transient fluid dynamics, airflow distribution, heat recovery, water consumption, and electrical losses beyond the stated fixed overhead. It must not be used for facility design or operational control without measured data, plant-specific models, and controls engineering review.
