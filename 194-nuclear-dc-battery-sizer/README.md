# Emergency DC battery sizing screen

## In plain words

**Can a backup battery supply a brief heavy load near the end of an outage?**

1. The input describes which DC loads turn on and off during each part of a hypothetical outage.
2. The sizing calculation accounts for discharge rate, aging and temperature. A second calculation follows the battery voltage as the loads change, and a battery is chosen only if it passes both.
3. Find the lowest voltage as well as the total energy used. A short surge can cause a voltage shortfall while the model still shows stored energy.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#194)** · [View the plotting code](scripts/plot_results.py)

Battery fill follows bus voltage over the recorded range.

[![Emergency DC battery sizing · Bus voltage · Time (h)](../docs/motion/194.gif)](https://shonzinger-spec.github.io/ee-portfolio/#194)

**Reading the results**

Find the lowest bus voltage and compare its timing with the current profile. Then check how much charge remains. In this example the voltage is lowest at the end. A large surge can move the minimum earlier or call for a larger battery.

## Implementation

This educational Python utility screens a synthetic 125 V lead-acid emergency DC duty cycle and simulates end-of-life battery and bus voltage. It uses a section-by-section load-increment calculation with a configurable Peukert-shaped rate-capacity curve, then applies separate aging, temperature, and design-margin factors. The curve is capped at 1.2 A per rated ampere-hour, because Peukert's law alone would let a 250 Ah battery supply about 5,400 A for a minute. It rounds the requirement up to a configurable candidate-cell-capacity list, and moves to a larger candidate if the bus voltage falls too low. If none passes, the command ends with an error. A lumped transient model tracks SOC, polarization voltage, battery internal resistance, feeder resistance, and bus capacitance over the complete multi-hour load profile.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Bus voltage soc](docs/img/bus_voltage_soc.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
./tests/negative_gate.sh
python3 battery_sizer.py --out output/demo
```

The CLI writes `transient.csv`, `summary.json`, and `bus_voltage.svg`. The default synthetic duty cycle is eight hours and contains continuous load changes plus momentary valve and breaker-coil events. The defaults produce a screened C8 requirement of about 208.6 Ah, select a 250 Ah candidate, and show a 115.55 V minimum modeled bus voltage against the illustrative 105 V cell-string cutoff. Adding a 200 A surge in the last minute to a 20 A load raises the requirement to 494 Ah. This pass is only the output of this assumed model.

## Standards scope

IEEE 485-2020 is listed by IEEE SA as an active recommended practice for sizing lead-acid batteries in stationary float-service applications. IEEE's scope says it describes DC load definition and battery sizing; it does not cover installation, maintenance, qualification, other chemistries, overall DC-system design, or charger sizing. This project uses an explicit synthetic Peukert curve because no vendor discharge tables were supplied, so its section/rate-factor calculation is only IEEE 485-inspired. It does not implement or claim conformity with the licensed standard.

Class 1E equipment qualification has separate requirements. NRC Regulatory Guide 1.210 Revision 1 (June 2024) endorses IEEE 650-2017 with clarifications for qualification of Class 1E battery chargers, inverters, and UPS systems; this script does not address that qualification. See [IEEE SA IEEE 485-2020](https://standards.ieee.org/ieee/485/6726/) and [NRC Regulatory Guide 1.210 Revision 1](https://downloads.regulations.gov/NRC-2022-0151-0006/content.pdf#page=1).

## Limits

Cell resistance is scaled inversely with capacity from a 250 Ah reference. The duty has no extra "random" load placed at the worst moment, which a real study would add. All loads, cell candidates, correction factors, OCV/SOC relation, polarization, resistance, temperature behavior, and feeder values are illustrative and should be replaced with the selected vendor's duty-cycle discharge data and plant design inputs. The model omits cell variation, charger/rectifier behavior, inverter dynamics, fuses/breakers, cable inductance, protection coordination, equipment qualification, and safety margins required by a plant-specific analysis. The minimum-voltage screen is not a licensing or acceptance test. It is not a nuclear battery design, IEEE compliance tool, safety analysis, or operating recommendation.

See the [review record](OPUS_REVIEW_REQUIRED.md).
