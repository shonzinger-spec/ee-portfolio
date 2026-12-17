# Two-terminal traveling-wave fault locator (simulated, open source)

## In plain words

A line fault launches a disturbance toward both terminals. If the fault is off center, one terminal sees the disturbance first. The locator combines that time difference with the modeled propagation speed to estimate where the fault began.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#23)** · [View the source data](docs/terminal_waveforms.csv)

Markers compare terminal currents as the transient arrives at each end of the line.

[![Traveling-wave fault location · Terminal A and Terminal B · Time (s)](../docs/motion/23.gif)](https://shonzinger-spec.github.io/ee-portfolio/#23)

**Reading the results**

Look for the first abrupt change at each end. Later peaks can include reflections, so choosing the largest peak can give a different answer. The model’s known fault location provides a reference for evaluating the timing estimate.

## Implementation

This project creates synthetic current and voltage transients at both terminals of a long transmission line after a high-resistance fault. Distributed inductance and capacitance set wave speed and characteristic impedance; line resistance and shunt conductance approximate low-loss attenuation. A matched-filter cross-correlation estimates arrival times, and the synchronized two-ended time-difference equation estimates distance.

## Simulation output

![Waveforms](docs/waveforms.png)

## Run

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make test
make negative
make run
```

`make run` creates `docs/terminal_waveforms.csv` and `docs/waveforms.png`; `docs/run.log` records the sample case. Tests exercise fault positions across the line, high-impedance current pulses, noise, and endpoint clock correction. The negative gate reverses the location equation and confirms the location test detects it.

This is a synthetic analytical traveling-wave model, not a full frequency-dependent telegrapher-equation solver or a field-validated protection relay. It omits detailed line geometry, frequency-dependent parameters, terminal reflections, CT/sensor transfer functions, GPS/PTP clock errors beyond the injected offset, fault inception angle, and relay decision logic. A modeled result within the target tolerance does not establish real-world locating accuracy.

Independent Opus review is pending; see [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
