# EV 800 V smart fast-charger controller

## In plain words

**Why might a fast charger deliver less current than requested?**

1. The simulated battery reports its condition to the charger. The controller chooses a current target subject to the charging limits, and stops if a reading is missing or impossible.
2. The power stage takes time to reach the target. As the pack changes, the controller updates the request.
3. Compare the target with actual current during thermal stress. A falling target indicates a limit taking effect, while a gap after a step shows response lag.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#54)** · [View the source data](output/)

The two modules display actual charging current and the controller target.

[![Fast charging · Actual and Target · Time (s)](../docs/motion/54.gif)](https://shonzinger-spec.github.io/ee-portfolio/#54)

**Reading the results**

Compare the thermal-stress run with the default run. When the target itself changes, the controller is receiving a new request. A gap between actual and target current shows how the simulated power stage follows that request, in both directions. A stop, such as the one at 55 °C, opens at once.

## Implementation

Prompt 54: an open-source Python simulation of an 800 V class DC fast charger and a battery management system (BMS). A checksummed BMS telemetry frame carries cell voltage, pack voltage, state of charge, and core temperature into a CC/CV controller. A charger current loop tracks the BMS request subject to station voltage/power limits. The BMS tapers at cell-voltage limits, does not charge below 0 °C, limits current to 30% up to 10 °C, and steps down at 45 °C, 50 °C, and 55 °C. Each hot step clears 2 °C lower, so the current does not switch rapidly at a threshold.

The pack, charger limits, thermal network, cell model, and communication telegram are simulated assumptions. This is not a charging protocol standard implementation, high-voltage equipment design, battery-safety validation, or a hardware-ready controller.

## Simulation output

![Charge profile](output/charge_profile.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m evcharger --out output
python3 -m pytest
./tests/negative_gate.sh
```

In the default run, heating at 1C takes the core just past 45 °C, so the first thermal step acts for about nine minutes.

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and the [review record](OPUS_REVIEW_REQUIRED.md).
