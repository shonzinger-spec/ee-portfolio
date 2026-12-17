# Peak current-mode buck converter loop model (simulated, open source)

## In plain words

**How does a small load disturbance travel through a converter’s control loops?**

1. The model starts from a steady operating point and approximates how small changes affect inductor current and capacitor voltage.
2. The inner loop controls current while the voltage loop adjusts the current request. The calculation includes losses in the inductor and capacitor.
3. A load step shows the output deviation and any ringing. The approximation is most useful near the operating point where it was derived.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#24)** · [View the source code](run_analysis.py)

[![Peak current mode control · Output deviation · Time (ms)](../docs/motion/24.gif)](https://shonzinger-spec.github.io/ee-portfolio/#24)

**Reading the results**

The vertical axis shows the change in output voltage around the operating point. A reading of 0.01 V means a 10 mV shift. Use the frequency plots below to connect the transient response with loop gain and phase.

## Implementation

A state-space averaged model of a synchronous buck converter linearized around an operating point. The power stage includes inductor DCR and capacitor ESR. A peak-current-mode modulator includes current-sense gain and an artificial slope-compensation ramp; a PI voltage controller is analyzed through open-loop and closed-loop frequency responses. The project also integrates a small-signal reference step response.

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

The run writes `docs/loop_response.png`; `docs/run.log` records the operating point and calculated margins. Parameters and results are illustrative and depend on the configured load and parasitics. This averaged model omits switching ripple, sampling/PWM delay, current-limit saturation, quantization, nonlinear startup, and component tolerances. It is not a hardware stability guarantee or a substitute for a switching simulation and bench validation.

Independent Opus review is pending; see [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
