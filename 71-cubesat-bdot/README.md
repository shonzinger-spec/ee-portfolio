# 71 - CubeSat ADCS B-dot magnetic detumbler (LEO simulation)

## In plain words

**How can a small satellite slow its tumble without firing a thruster?**

1. A simulated magnetometer records how Earth’s magnetic field changes in the rotating spacecraft’s frame.
2. The controller uses that change to command magnetic coils. Their interaction with the surrounding field produces a torque that changes the rotation.
3. Run the same initial tumble with the coils disabled. The difference in spin rate over successive orbits shows how much rotation the controller removes.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#71)**

The two cubes rotate at scaled rates integrated from spin magnitudes. A single display axis replaces full attitude.

[![CubeSat detumbling · B-dot and Uncontrolled · Orbits](../docs/motion/71.gif)](https://shonzinger-spec.github.io/ee-portfolio/#71)

## Simulation output

![Bdot detumble](docs/img/bdot_detumble.png)

## Design and test details

- **What it is:** a flight-control **simulation of a CubeSat's attitude determination and control system (ADCS)** right after deployment: a 500 km circular LEO orbit, a tilted-dipole geomagnetic field model in ECI, rigid-body attitude dynamics (quaternion + body rates, RK4), a simulated magnetometer, and the classic cross-product **B-dot control law** `m = -k·Ḃ/|B|²` driving saturated magnetorquer rods, starting from a chaotic tip-off spin.
- **Why it matters:** right after deployment a CubeSat tumbles at several rad/s and must detumble before anything else works. B-dot is the standard energy-dissipative law: it commands the rod dipole anti-parallel to the field's rotation in the body frame, so `m × B` always opposes the spin. The physics chain - orbit, dipole field, correct frame transform, live Ḃ estimator, rod saturation - each part is load-bearing; break any one and the satellite does not detumble.
- **What was done:** `adcs/orbit.py` (circular orbit, tilted dipole B-field), `adcs/dynamics.py` (quaternion kinematics, Euler equation with `m × B`, RK4), `adcs/bdot.py` (finite-difference Ḃ estimator + saturated law). Verified the usual way: a 9-check validation script, 5 pytest tests, and 8 mutants of the physics/controller that the checks must catch.
- **Headline result:** all **9/9** checks pass - orbit period 5668.1 s (textbook 500 km LEO); dipole field 3.07e-5 T at the magnetic equator and exactly 2x at the pole, falling as `(R_e/r)³` with altitude; the finite-difference Ḃ estimator matches the analytic dB/dt to 0.0%; starting from |ω| = 4.39 rad/s the B-dot controller brings it to **1.71 rad/s after 2 orbits** while the uncontrolled satellite retains 2.0x the rotational energy; rods never exceed 0.2 A m²; energy is down to 22% of initial. **5/5** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is a simulation of disclosed textbook models (point-mass orbit, tilted dipole). No satellite, no flight data, no ADCS performance claim for any real spacecraft.

| Item | Value |
|---|---|
| Orbit (simulated) | circular LEO 500 km, T = 5668.1 s, 2 orbits simulated, dt = 0.5 s |
| Field (simulated) | tilted dipole 11.5°, 3.07e-5 T equator / 6.14e-5 T pole at surface, (R_e/r)³ falloff |
| Body | I = diag(0.01, 0.012, 0.02) kg m²; tip-off \|ω\| = 4.39 rad/s |
| Controller | B-dot m = -k Ḃ/\|B\|², k = 2e-6, rods \|m\| ≤ 0.2 A m², 2 Hz |
| Result | \|ω\| 4.39 → 1.71 rad/s; energy 22% of initial; uncontrolled keeps 2.0x energy |
| Determinism | RK4 + analytic field, no randomness |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests; scipy listed for consistency with the repo). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 9 checks, metrics, figure in docs/img/  (~20 s)
python3 -m pytest                # 5 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken physics/controller versions  (~2 min)
```

The library on its own:

```python
import numpy as np
from adcs import orbit_state, dipole_field_eci
r, v, n = orbit_state(0.0)
b = dipole_field_eci(r)
print(f"orbit rate {n:.3e} rad/s, |B| at 500 km = {np.linalg.norm(b):.3e} T")
```

## Engineering why

Each stage of the physics chain is pinned: O01 anchors the orbit to the textbook 500 km period (catches a wrong μ, mutant M6), B01/B02 anchor the dipole structure (equator/pole ratio exactly 2, altitude scaling — mutant M2 drops the `3(m·r̂)r̂` term and fails), B03/D03 pin the smoothness of the field and the Ḃ estimator against the analytic derivative (mutant M3 kills the estimator), D01/D02/D05 pin actual detumbling vs the uncontrolled case (mutants M1 sign flip, M4 wrong frame, M7 no quaternion normalization, M8 stale control rate all fail), D04 pins rod saturation (mutant M5).

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no satellite was flown.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  O01 circular orbit; period matches 2 pi sqrt(r0^3/mu) AND 5668 s   r spread 1.86e-09 m, T = 5668.1 s   PASS
  B01 dipole equator = C/R^3, pole = 2 C/R^3                         eq 3.0704e-05, pole 6.1408e-05 T   PASS
  B02 field varies along orbit and drops as (R_e/r0)^3              ratio 1.058; x0.797 vs surface      PASS
  B03 field smooth: h=0.01 s vs h=1 ms central differences agree    rel diff 3.93e-10                   PASS
  D03 finite-difference B_dot matches analytic dB/dt within 2%      1.623e-08 vs 1.623e-08 T/s          PASS
  D01 B-dot detumbles 4.39 -> 1.71 rad/s over 2.0 orbits            end 1.71128 rad/s                   PASS
  D02 uncontrolled retains > 1.8x the controlled energy             5.85e-02 vs 2.93e-02 J (ratio 2.00) PASS
  D04 rod dipole never exceeds 0.2 A m^2                            max |m| = 0.2000                    PASS
  D05 rotational energy dissipated to < 30% of initial              E1/E0 = 22.3%                       PASS

9/9 checks passed
exit code 0
```

Figure: `docs/img/bdot_detumble.png` (|ω| vs time in orbits, B-dot controlled vs uncontrolled, log scale).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_adcs.py .....                                                  [100%]

============================== 5 passed in 0.07s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   B-dot sign flipped                   caught      failing: D01, D02, D05
  M2   dipole 3(m.r)r term dropped          caught      failing: B01, B02, B03, D03, D01, D02, D05
  M3   B-dot estimator dead                 caught      failing: D03, D01, D02, D05
  M4   field used in wrong frame            caught      failing: D01, D02, D05
  M5   rod saturation removed               caught      failing: D04
  M6   gravitational parameter wrong        caught      failing: O01
  M7   quaternion not normalized            caught      failing: D01, D02, D05
  M8   control rate stale (0.2 Hz)          caught      failing: D01, D02, D05

8/8 mutants caught
exit code 0
```

## Layout

```
adcs/                      orbit.py (orbit + dipole field), dynamics.py (quat/Euler/RK4), bdot.py (controller)
main.py                    9-check validation script + figure
tests/                     5 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
