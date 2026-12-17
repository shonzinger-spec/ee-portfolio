# AVR/PSS lead-lag tuning study

## In plain words

**Can a generator stabilizer damp oscillations at several different load levels?**

1. The program builds a small model of generator and voltage-regulator behavior at five operating points.
2. It identifies oscillations that decay slowly and searches for stabilizer timing settings that improve the weakest case.
3. Compare the least damped oscillation before and after tuning at every load. A good result at one point can hide poor damping elsewhere.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#198)** · [View the source code](avr_pss_tuning.py)

[![Generator voltage and stability control · AVR and AVR + PSS · Time (s)](../docs/motion/198.gif)](https://shonzinger-spec.github.io/ee-portfolio/#198)

**Reading the results**

Compare the spacing and decay of successive rotor-angle peaks after the disturbance. The spacing indicates the oscillation period, while the shrinking envelope indicates damping. The loading sweep below shows how that comparison changes with the operating point.

## Implementation

This Python project builds a synthetic reduced-order study on a 1500 MVA machine base. It evaluates five loading points, assembles a two-area equivalent against a stiff reference, models a first-order AVR field channel and a supplementary PSS-to-electrical-torque channel, optimizes lead-lag parameters against the weakest tracked oscillatory-mode damping, and writes a JSON report and plot.

## Simulation output

![Avr pss tuning](outputs/avr_pss_tuning.png)

## Model

The states are area-1 rotor-angle/speed deviation, area-2 rotor-angle/speed deviation, field/exciter deviation, and two realization states for the PSS. Both areas have synthetic synchronizing connections to a stiff reference; `Kt` couples the areas. The reduced equations are:

```text
d(delta_i)/dt = 2*pi*60*speed_deviation_i, i in {1,2}
2H1*d(speed1)/dt = -D1*speed1 -(K1+Kt)*delta1 + Kt*delta2 - Ke*field_deviation - PSS_torque(speed1)
2H2*d(speed2)/dt = -D2*speed2 + Kt*delta1 -(K2+Kt)*delta2
Ta*d(field_deviation)/dt = -field_deviation - Ka*Kv*delta1
PSS(s) = K*(s*Tw/(1+s*Tw))*((1+s*Tlead)/(1+s*Tlag))
```

The PSS washout is fixed at 10 s for this study. `K1`, tie torque `Kt`, and `Ke` vary with loading according to explicit synthetic assumptions in the source. A deterministic differential evolution search selects gain, lag time, and lead-to-lag ratio within declared bounds. It maximizes the minimum damping ratio across loading points while requiring closed-loop stability and keeping the tracked mode frequency within 30% of its AVR-only value.

## Run

```sh
python3 -m pip install -r requirements.txt
python3 avr_pss_tuning.py --output-dir outputs
python3 -m pytest -q
```

The CLI reports the tuned settings, before/after damping and tracked frequency at each operating point, and validation flags. It writes `avr_pss_report.json` and `avr_pss_tuning.png` to `outputs/` by default.

## Limits and review

This is a linear synthetic modal proxy, not a nonlinear generator, specific IEEE excitation-system model, turbine, transmission-network, or nuclear-plant model. The 1500 MVA rating is a base label; it is not validated unit data. The coupled two-area equivalent represents an inter-area-like oscillation, but it is not a network-wide validated grid mode. The PSS-to-torque path is a reduced linear equivalent and is not inserted into an AVR model by a standard block diagram. The project does not establish a real-time execution deadline, plant tuning, grid-code compliance, or safe operational settings.

[IEEE Std 421.5-2016](https://standards.ieee.org/ieee/421.5/5356/) is an active recommended practice describing excitation-system and PSS models for stability studies, including the use of field test data to obtain model parameters. This project does not implement or claim conformance with that standard; its parameterization is synthetic. Independent review is pending; see [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
