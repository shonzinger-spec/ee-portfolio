# 99 - Servo motor anti-cogging feed-forward calibration (synthetic axis)

## In plain words

**Can a motor compensate for a magnetic disturbance that repeats every revolution?**

1. The simulation moves the shaft slowly in both directions and records how much torque is needed at different angles.
2. It builds a position-indexed table of the repeating disturbance. During normal motion the drive uses that table to apply an opposing correction.
3. Compare speed variation over the same angles with the table enabled and disabled. A reduction at repeating positions indicates that the compensation addresses the modeled disturbance.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#99)**

Alternating sectors compare speed ripple with compensation off and on. Each channel uses its own range.

[![Servo cogging compensation · Feedforward off and Feedforward on · Time (ms)](../docs/motion/99.gif)](https://shonzinger-spec.github.io/ee-portfolio/#99)

## Simulation output

![Cogging profile](docs/img/cogging_profile.png)

![Calibration convergence](docs/img/calibration_convergence.png)

![Ripple spectrum](docs/img/ripple_spectrum.png)

![Tracking demo](docs/img/tracking_demo.png)

## Design and test details

- **What it is:** a program that simulates the calibration cycle and runtime compensation of an industrial brushless servo drive whose shaft has position-dependent "cogging" - a magnetic torque ripple that repeats every fraction of a revolution and makes the axis judder at low speed no matter how good the tuning is. The program drags the axis slowly in both directions, learns a torque correction table (one entry per 0.25 degrees of shaft angle), and then plays that table back as feed-forward torque in real time.
- **Why it matters:** a velocity PI loop cannot follow a disturbance that repeats 60-180 times per revolution - at 60 rpm that is 60-180 Hz, right at and above the loop's bandwidth - so the ripple passes straight into the finished surface of a CNC axis, the tracking jitter of a telescope mount, or the audible whine of a robot joint. Anti-cogging feed-forward is the standard industrial fix, and a bad calibration (wrong sign, too few points, too few averages, misaligned encoder) makes the ripple *worse*, which is why this project gates every safeguard with a check that must fail when the safeguard is broken.
- **What was done:** I built the whole chain in Python - a 12-slot/10-pole PMSM mechanical model with three cogging harmonics (22.0/9.5/4.2 mN*m at 60/120/180 per mechanical revolution), viscous + Coulomb friction, a 20-bit absolute encoder, and a 10 kHz PI velocity loop with conditional anti-windup; a two-pass bidirectional calibration drag (16 revolutions per direction at 2.9 rpm, transducer noise 2.0 mN*m) whose CW/CCW pairing cancels friction exactly in the mean and whose per-bin residual is band-limited to the cogging orders before it is accumulated; a second learning pass that runs with the pass-1 map active so the loop measures only the remaining map error; and a periodic linear-interpolation lookup indexed by the quantized encoder. It is tested the way a validation engineer would: a 15-check scripted validation, 38 unit and regression tests, and 8 deliberately broken versions of the method that the checks must catch.
- **Headline result:** the two-pass map recovers all three cogging harmonics to 0.23 mN*m worst error (17.20 mN*m RMS truth) with 0.21 mN*m bin residual RMS, and a single direction-paired revolution leaves the DC at 0.001 mN*m (Coulomb + viscous cancelled). At 60 rpm the velocity ripple drops from 19.96 to 0.415 mrad/s (**48x**) and the velocity loop's own torque burden from 7.03 to 0.421 mN*m (**17x**), while the *total* commanded torque still contains the full physical cogging - feed-forward moves the burden out of the loop, it does not delete the torque. On a 20 rad/s trapezoidal move the cruise position ripple at the cogging orders halves (13.9 -> 6.3 urad, 2.2x) on top of a 459 urad encoder-quantization limit cycle that no torque correction can touch. The one-pass quick calibration lands at 1.07 mN*m worst harmonic error - usable, and 5x worse than the learned map.
- **Try it:** `python3 main.py`

Everything is simulation. The motor, encoder, transducer and friction constants are assumptions made for this project so the example has something to calibrate; no hardware was built, no drive firmware exists here, and nothing is a compliance, safety or fitness-for-sale claim about any real servo product.

| Item | Value |
|---|---|
| Plant | J 2.4e-3 kg*m^2, viscous b 0.9e-3 N*m*s/rad, Coulomb 6.0 mN*m (tanh-smoothed at 0.05 rad/s), torque limit +/-1.20 N*m, RK4 at the 10 kHz control step with ZOH input |
| Cogging truth | 12-slot 10-pole PMSM, LCM 60 periods/rev; harmonics 22.0/9.5/4.2 mN*m at 60/120/180 per rev (RMS 17.20 mN*m); T_cog = -dU/dtheta verified to 1e-8 N*m; spectrum clean to 1.7e-13 mN*m spurious |
| Encoder | 20-bit absolute (1,048,576 counts/rev, LSB 5.98e-6 rad); velocity feedback = quantized-angle finite difference over 2 ms (LSB 3.0 mrad/s) - no observer |
| Drive | 10 kHz PI (Kp 0.36 N*m/(rad/s), Ki 13.5 N*m/rad, crossover ~24 Hz), integral clamp 0.6 N*m + conditional freeze (anti-windup pair), symmetric torque ceiling |
| Calibration | 1440 bins (0.25 deg), 0.3 rad/s bidirectional drag at 2 kHz, 16 revs/direction (2 skipped), transducer sigma 2.0 mN*m (seed 9900), 2 learning passes, learned update band-limited to order <= 240 |
| Map quality | harmonic recovery 22.09/9.66/4.43 vs 22.0/9.5/4.2 mN*m (worst err 0.229, lim 0.35); bin residual RMS 0.211 mN*m (lim 0.30; 1-pass ~1.1); DC -0.001 mN*m (lim 0.02); map RMS 17.333 vs 17.203 theory (0.8%); min visits 387 per bin per direction |
| Runtime (60 rpm sweep) | velocity ripple 19.96 -> 0.415 mrad/s (48.1x); loop (PI-part) torque ripple 7.03 -> 0.421 mN*m (16.7x); total command ripple stays 17.30 mN*m - the physics, not a failure |
| Move (20 rad/s, 300 rad/s^2) | cruise position ripple at cogging orders 13.88 -> 6.26 urad (2.2x); total position RMS 459 urad - the quantized-velocity limit cycle (~order 2600/rev), disclosed, not cogging |
| Interpolator | exact at bin centres (err 5.6e-18 N*m), max deviation 5.62e-7 N*m inside the |f''|w^2/8 bound 5.65e-7, wrap jump 1.0e-11 N*m; scalar/vector paths identical |
| Saturation | 100 rad/s step: peak torque 1.200 N*m (ceiling respected), overshoot 0.285 rad/s with the anti-windup pair; ~100 rad/s when the pair is removed (M7) |
| Edge cases | 1-rev 1-pass quick cal worst harmonic error 1.07 mN*m (lim 1.5); 8/8 invalid configs raise ValueError; FF-disabled drive bit-identical to a map-free drive |
| Seeds | calibration noise 9900/10900 (pass 1/2 blocks); all other results deterministic |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware or data files are needed.

```
pip install -r requirements.txt
python3 main.py                  # 15 checks, metrics, figures in docs/img/  (~35 s)
python3 -m pytest                # 38 unit and regression tests  (~30 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the method  (~3 min)
```

The library on its own:

```python
from servo_cogging import (PlantConfig, DriveConfig, CalibrationConfig,
                           run_calibration, VelocityServo, steady_sweep)

plant, drive = PlantConfig(), DriveConfig()
res = run_calibration(plant, drive, CalibrationConfig())     # ~30 s
servo = VelocityServo(plant, drive, map_=res.map, feedforward=True)
rec = servo.run(steady_sweep(6.283, 2.0, drive.ts_s))        # 60 rpm, FF on
```

## Engineering why

The calibration is two identities stacked. The first is spatial: at constant drag speed the torque balance reads `T_pi(theta) = J*thetadd + b*w + T_c + (T_cog - T_ff)`, and since cogging is position-locked while viscous drag flips sign with travel direction and Coulomb flips with it, the CW/CCW paired mean cancels both frictions *exactly* and leaves only the negated map error (measured DC: -0.001 mN*m). The second is temporal: the loop can only reject the cogging disturbance by a factor |1+L| at the cogging frequency (~21x at 18 rad/s drag), so a one-pass map inherits ~1 mN*m of loop residue - which is why pass 2 exists: dragging with the pass-1 map active, the loop sees only the 1 mN*m error, rejects it 20x again, and the accumulated table converges geometrically (1.13 -> 0.21 mN*m bin residual). Two details make it honest: the learned update is band-limited to order 240 because the raw residual carries the feed-forward *interpolation* signature (the piecewise-linear lookup cannot follow order 180 exactly - visible as an order-180 spike in the raw residual that would poison the map), and the pass measures the PI-part torque because the *total* command always contains the full physical cogging no matter what the map does.

At runtime the numbers say what anti-cogging actually buys: the loop's bandwidth (~24 Hz) sits below the 60-180 Hz ripple, so with FF off the PI sees 7.03 mN*m of ripple and passes the rest into velocity error (19.96 mrad/s); with FF on the burden falls 17x and the velocity ripple 48x - but the total command still carries all 17.3 mN*m of cogging, because the motor *is* what makes it. The disclosed limit is the encoder: a 20-bit absolute encoder differentiated over 2 ms quantizes the loop's own feedback (3.0 mrad/s LSB), which drives a small limit cycle worth ~459 urad of position RMS at 20 rad/s - an order-2600-per-rev artifact no torque table can remove, and exactly why the move metric counts only the cogging-order content (13.9 -> 6.3 urad).

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-13 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-13, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
[1] Plant model (cogging + friction + energy)
  P01 cogging spectrum matches pinned harmonics            worst line err 6.94e-15 mN*m, worst spurious 1.72e-13 mN*m (lim 1e-6 mN*m each) PASS
  P02 CW drag torque = b*w + T_c at 2 rad/s                measured 7.742 mN*m vs law 7.800 mN*m (tol 0.3) PASS
  P03 spin-down: dE + integral(P_diss) = 0                 |dE+P_diss| 5.249e-06 J vs dissipated 2.805e-02 J (tol 0.1%) PASS
[2] Calibration cycle (bidirectional drag, 1440 bins, 2 passes)
  C01 map recovers cogging harmonic amplitudes             worst |A_hat-A| 0.2294 mN*m (lim 0.35), bin residual RMS 0.2107 mN*m (lim 0.30; a 1-pass cal sits at ~1.1) PASS
  C02 direction pairing cancels Coulomb + viscous DC       map DC -0.0010 mN*m (lim 0.02)                 PASS
  C03 map RMS matches theoretical cogging RMS              map 17.333 mN*m vs theory 17.203 mN*m (tol 2%) PASS
  C04 every bin well-visited in both directions            min visits 387 over 64 revs dragged (lim 300)  PASS
[3] Runtime feed-forward (steady 60 rpm sweep)
  R01 velocity ripple crushed by feed-forward              ripple 19.96 -> 0.415 mrad/s (48.1x, lim 5x)   PASS
  R02 velocity-loop torque burden crushed by FF            PI-part ripple 7.03 -> 0.421 mN*m (16.7x, lim 5x and 1.0 mN*m) PASS
  R03 cruise position ripple at cogging orders shrinks     worst order amplitude 13.88 -> 6.257 urad (2.2x, lim 2x) PASS
[4] Interpolator and edge cases
  E01 interpolator exact at centres, bounded + continuous  centre err 5.6e-18 (lim 1e-12), max dev 0.0006 mN*m (bound 0.0006), wrap jump 1.0e-11 PASS
  E02 FF-disabled drive identical to map-free drive        torque/velocity arrays bit-identical (5000 steps) PASS
  E03 torque ceiling respected, no integrator windup       overshoot 0.29 rad/s (lim 10.0), peak |T| 1.200 N*m (lim 1.2), saturating: True PASS
  E04 1-rev 1-pass quick cal bounded (coarse but usable)   worst |A_hat-A| 1.0704 mN*m (lim 1.5) vs 16-rev 2-pass 0.35 limit PASS
  V01 invalid configurations rejected                      8/8 raised ValueError

15/15 checks passed
```

### Unit and regression tests

`python3 -m pytest` (docs/pytest.log): 38 tests across plant physics (periodicity, spectrum, potential-gradient identity, spin-down energy balance, RK4 convergence order, encoder quantization), servo tracking/saturation/anti-windup, calibration pairing and convergence, interpolation wraparound, and profile/metric mathematics.

```
tests/test_calibrate.py ..........
tests/test_drive.py ........
tests/test_feedforward.py ........
tests/test_plant.py ..........
tests/test_profiles_metrics.py .......

============================= 38 passed in 28.59s ==============================
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log): each mutant breaks exactly one safeguard and must be caught by at least one FAILING check (a crash is reported separately and does not count).

```
baseline: all checks pass
  M1   interpolation law broken (nearest-bin staircase)     caught      failing: E01
  M2   map sign inverted (drive adds cogging)               caught      failing: R01, R02, R03
  M3   direction pairing broken (CW mean only)              caught      failing: C01, C02, C03
  M4   map resolution 1440 -> 360 bins (order-180 aliases)  caught      failing: C01, C03
  M5   averaging thinned 16 -> 2 revs/direction             caught      failing: C04
  M6   feed-forward bypassed (map loaded, never applied)    caught      failing: R01, R02, R03
  M7   anti-windup removed (freeze + clamp)                 caught      failing: R03, E03
  M8   encoder-to-map angle offset one bin                  caught      failing: C01, C03

8/8 mutants caught
```

### Figures

| Figure | Shows |
|---|---|
| `docs/img/cogging_profile.png` | the 60-period-per-rev cogging torque curve with the learned 1440-point map overlaid |
| `docs/img/ripple_spectrum.png` | loop torque burden spectrum at 60 rpm, feed-forward off vs on (orders 60/120/180 marked) |
| `docs/img/velocity_ripple.png` | 150 ms velocity-error window at 60 rpm with and without FF |
| `docs/img/tracking_demo.png` | trapezoidal move: velocity reference vs actual, and position error |
| `docs/img/calibration_convergence.png` | 1-pass bin residual vs revolutions averaged, with the 2-pass result marked against the C01 limit |

## Project layout

```
servo_cogging/plant.py        mechanical model: cogging harmonics, friction, RK4, quantizing encoder
servo_cogging/drive.py        10 kHz PI velocity loop: anti-windup, saturation, feed-forward adder
servo_cogging/calibrate.py    bidirectional drag, direction pairing, band-limited iterative learning
servo_cogging/feedforward.py  compensation map: validation + periodic linear interpolation
servo_cogging/profiles.py     steady sweep + trapezoidal move (analytic position)
servo_cogging/metrics.py      angle folding, harmonic spectra, ripple statistics
main.py                       15-check validation, metrics, figures
tools/negative_gate.py        8 mutants vs the checks
tests/                        38 pytest unit/regression tests
docs/                         logs (pytest, main_py, negative_gate) + figures
```

*(simulated, open source)*
