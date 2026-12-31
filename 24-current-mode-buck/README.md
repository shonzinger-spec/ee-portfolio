# Peak current-mode buck converter loop model (simulated, open source)

## In plain words

**How does a small load disturbance travel through a converter’s control loops?**

1. The model starts from a steady operating point and approximates how small changes affect inductor current and capacitor voltage.
2. The inner loop controls current while the voltage loop adjusts the current request. The calculation includes losses in the inductor and capacitor, and a second simulation switches every cycle to check it.
3. A load step shows the output deviation and any ringing. The approximation is most useful near the operating point where it was derived.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#24)** · [View the source code](run_analysis.py)

[![Peak current mode control · Output deviation · Time (ms)](../docs/motion/24.gif)](https://shonzinger-spec.github.io/ee-portfolio/#24)

**Reading the results**

The vertical axis shows the change in output voltage after the load rises by 1 A. A reading of -0.01 V means a 10 mV dip. Use the frequency plots below to connect the transient response with loop gain and phase.

## Implementation

A state-space averaged model of a synchronous buck converter linearized around an operating point. The power stage includes inductor DCR and capacitor ESR. The peak-current loop includes current-sense gain, an added slope-compensation ramp and once-per-cycle sampling, following R. B. Ridley's small-signal model. A PI voltage controller with a high-frequency pole closes the outer loop. A separate simulation finds the switching instant of every cycle and uses none of the averaged model.

| Example: 48 V to 30 V, 10 A, 50 kHz | Result |
|---|---|
| Voltage loop crossover | 2.2 kHz |
| Phase margin, worst crossing | 80° |
| Gain margin | 19.9 dB |
| Dip after a 1 A load increase, averaged model | 127 mV |
| Same dip, switching simulation | 121 mV |

## Simulation output

![Loop response](docs/loop_response.png)

## Run

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make test
make negative
make run
```

The run writes `docs/loop_response.png` and prints the operating point and margins. Parameters and results are illustrative and depend on the configured load and parasitics. Both models omit controller delay and limits, a current limit, startup, dead time, switching loss, and component tolerances. It is not a hardware stability guarantee or a substitute for bench validation.

The negative gate breaks nineteen rules one at a time and requires a test to fail for each. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
