# 97 - AGV path tracking with Stanley steering (synthetic warehouse)

## In plain words

**How does a warehouse vehicle steer back onto its route after drifting sideways?**

1. The program finds the nearest part of the planned route and measures both sideways distance and the difference in heading.
2. The steering command combines those errors with vehicle speed. The simulated steering mechanism limits how quickly the wheels can turn.
3. Compare the requested and achieved angles after a disturbance. Then check the distance from the path to see whether the correction actually brings the vehicle back.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#97)**

The front wheels turn through the achieved steering angle. The chassis stays fixed for inspection.

[![Warehouse vehicle steering · Command and Achieved · Time (s)](../docs/motion/97.gif)](https://shonzinger-spec.github.io/ee-portfolio/#97)

## Simulation output

![Steering along the warehouse route](docs/img/warehouse_route.png)

## Design and test details

- **What it is:** a program that simulates an autonomous guided vehicle following a pre-mapped spline path around a warehouse - a 58 m closed circuit with rounded corners and one tight 2.6 m pillar detour - using the classic non-linear Stanley steering law, and measures how fast and how tightly the vehicle converges onto the path from bad starting poses.
- **Why it matters:** every warehouse AGV, automated forklift and robo-shuttle tracks a mapped route by repeatedly answering two questions - "where exactly am I relative to the path?" and "what steering angle brings my nose back onto it?" Stanley's answer (steer by the heading offset plus an arctangent of the cross-track error over speed) is the industry workhorse because it is one line of maths that self-stabilises across a 40:1 speed range - but it has four classic failure modes (sign conventions, the 90-degree slam at zero speed, the search-window seam at the route's start/finish line, and the +/-180 degree tangent seam of rectangular routes) that each look like a tuning problem and are actually bugs. This project gates all of them.
- **What was done:** I built the whole chain in Python - a centripetal Catmull-Rom spline through 28 waypoints resampled into a uniform 0.05 m arc-length table with tangents and seam-corrected signed curvature; a lap-aware local nearest-point search (+/-3 m window that wraps at the start/finish line and counts laps); a kinematic bicycle AGV (1.2 m wheelbase) with a 0.3 s drive lag, a 120 deg/s + 35 deg steering actuator chain and a 50 ms steering servo lag; and the Stanley law `delta = psi_e - atan2(k*e_ct, v + k_soft)` with front-axle cross-track and a curvature-based corner speed policy. It is tested the way a validation engineer would: an 11-check scripted validation, 36 unit and regression tests, and 9 deliberately broken versions of the method that the checks must catch.
- **Headline result:** the AGV converges from 1 m off-path (either side) to under 20 mm cross-track within 8.5-9.4 m of travel and never leaves the 25 mm band again, tracks the full 67 m lap at **7.7 mm RMS / 16.5 mm max** cross-track, holds the tight 2.64 m radius corner to 12.5 mm (steering demand 24.5 deg vs the 35 deg actuator limit), and recovers from a 0.5 m mid-route slip kick in 8.5 m - with the steering rate touching 118.6 of the allowed 120 deg/s exactly once, on the kick. On the settled straights the heading error is 0.52 deg RMS, while the corner-exit legs carry the expected ~L*kappa heading feedthrough (24 deg peak) that no pure cross-track controller can remove. Removing k_soft turns a parked-AGV 1 m correction into a full 90-degree slam (caught), and reintroducing the naive fmod heading wraparound makes the AGV U-turn off the circuit at the 180-degree tangent seam (caught - that bug was found and fixed during bring-up).
- **Try it:** `python3 main.py`

Everything is simulation. The warehouse, vehicle, actuators and speed policy are assumptions made for this project so the example has something to track; no vehicle was built, no warehouse exists here, and nothing is a compliance or safety claim about any real AGV product.

| Item | Value |
|---|---|
| Path map | 28 waypoints -> centripetal Catmull-Rom (uniform CR overshoots into a 0.09 m loop at the straight/arc junctions) -> 1164-sample arc table at 0.05 m; closed circuit 58.20 m; max curvature 0.379 1/m (min radius 2.64 m, steering demand 24.5 deg); spline passes through every waypoint to 0 m miss |
| Tracker | local nearest-point search +/-60 samples (+/-3 m), lap-aware wraparound (seam crossing increments the lap counter); signed cross-track positive left-of-path, heading error wrapped to [-pi, pi) |
| Vehicle | kinematic bicycle, rear-axle reference, L = 1.2 m; drive lag tau 0.3 s, v in [0, 2.5] m/s; steering rate 120 deg/s, angle 35 deg, servo lag 50 ms; pose RK4 at the 100 Hz control step with ZOH inputs |
| Stanley law | delta = psi_e - atan2(k*e_ct, v + k_soft), k = 1.0 1/s, k_soft = 0.5 m/s; cross-track at the FRONT axle (classic control point); speed policy min(2.0, sqrt(0.5/|curv|)) |
| Convergence | +1 m: under 20 mm after 9.4 m, then max 19.9 mm; -1 m: 8.5 m, then 20.0 mm (limits 12 m / 25 mm); left-right asymmetry 0.87 m |
| Full circuit | 1 lap completed over 66.9 m odometry; cross-track RMS 7.71 mm, max 16.45 mm (lim 30/150 mm); settled-straight heading 0.52 deg RMS (lim 1.0); corner-exit heading feedthrough peaks at 24.3 deg = L*kappa (expected, disclosed) |
| Tight corner | 2.64 m radius: max cross-track 12.48 mm (lim 50 mm); steering demand 24.5 deg of the 35 deg limit |
| Actuators | circuit + kick: max steer 24.0 deg (lim 35), max rate 118.6 deg/s (lim 120) - the kick's 11 degree correction step is exactly what the rate limiter is for |
| Slip kick | 0.5 m lateral translate at 30 m: peak 491 mm, back under 20 mm after 8.5 m (lim 10 m) |
| Creep guard | v = 0, e = 1 m: command -63.1 deg = psi_e - atan2(k*e, k_soft) (lim 75 deg; k_soft removed gives the full 90 deg slam) |
| Edge cases | 8/8 invalid configs raise ValueError; deterministic throughout (no RNG anywhere in the loop) |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware or map files are needed.

```
pip install -r requirements.txt
python3 main.py                  # 11 checks, metrics, figures in docs/img/  (~2 s)
python3 -m pytest                # 36 unit and regression tests  (~1 s)
python3 tools/negative_gate.py   # the checks against 9 broken versions of the method  (~4 s)
```

The library on its own:

```python
from agv_stanley import (build_warehouse_path, VehicleConfig, StanleyConfig,
                         run_circuit)

path = build_warehouse_path()
res = run_circuit(path, VehicleConfig(), StanleyConfig())   # one lap + 15%
print(f"laps {res.laps}, RMS cross-track {np.std(res.e_ct_m[100:])*1e3:.1f} mm")
```

## Engineering why

Two seams and one stall are where path trackers actually die, and all three are covered here. The first seam is geometric: the route is a closed ring, so the tracker's local nearest-point search must wrap modulo the table at the start/finish line - the lap counter lives in exactly that wrap (M4 clamps it and the lap count pins the catch). The second seam is angular: a rectangular circuit's tangent passes through +/-180 degrees, and the heading error must wrap onto the circle there; the naive `fmod(a + pi, 2*pi) - pi` keeps C's sign-of-dividend rule and returns -336 degrees for a +24 degree correction, flipping the steering at the worst possible moment (M9 is that literal pre-fix bug, kept as evidence). The stall is speed: atan2(k*e, v) divides by the speed, so at v -> 0 any cross-track error commands a full 90 degrees - k_soft bounds the command to atan2(k*e, k_soft) = 63.4 degrees in the project's creep case (M7 removes it; E02's 75 degree bound catches the slam). Beyond the seams, the numbers show what Stanley can and cannot do: convergence from 1 m takes 8.5-9.4 m of travel because the correction rate is k*(v/(v+k_soft)) ~= 0.8/s, corner exits carry a heading feedthrough of L*kappa = 24 degrees that decays over ~5 m (why S02 measures only settled straights, 8 m away from any corner), and the slip-kick recovery spends the full steering rate budget - 118.6 of 120 deg/s - which is the honest sizing argument for the actuator.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
[1] Path map (spline circuit, arc table)
  M01 spline interpolates every waypoint                    worst waypoint miss 0.00e+00 m                  PASS
  M02 arc table uniform, corner inside steering limit       step 50.0-50.0 mm, min radius 2.64 m needs 24.5 deg (lim 35) PASS
[2] Cross-track convergence (1 m offsets, both sides)
  S01 1 m offsets converge and stay converged               +1 m: 9.4 m then 19.9 mm max; -1 m: 8.5 m then 20.0 mm max (lim 12 m, 25 mm) PASS
  E01 left/right convergence symmetric                      |9.4 - 8.5| = 0.87 m (lim 2)                   PASS
[3] Full circuit tracking
  S03 full lap tracked tightly                              laps 1, RMS 7.71 mm, max 16.45 mm over 67 m (lim 1 lap, 30 mm, 150 mm) PASS
  S02 heading error tight on settled straights              settled-straight RMS 0.52 deg over 740 samples (lim 1.0) PASS
  S04 tight corner tracked (curvature feedthrough)          max |e_ct| 12.48 mm inside the 2.6 m radius corner (lim 50 mm) PASS
[4] Actuator limits and edge cases
  E03 steer angle + rate limits respected (circuit + kick)  max |delta| 24.0 deg (lim 35), max rate 119 deg/s (lim 120) PASS
  E04 0.5 m slip kick recovers                              back under 20 mm 8.5 m after the kick (lim 10 m); peak after kick 491 mm PASS
  E02 creep command bounded by k_soft (no 90 deg slam)      v=0, e=1 m: delta -63.1 deg, cross-track term 63.4 deg (lim 75) PASS
  V01 invalid configurations rejected                       8/8 raised ValueError

11/11 checks passed
```

### Unit and regression tests

`python3 -m pytest` (docs/pytest.log): 36 tests across path-map fidelity (waypoints, uniform arc table, winding-corrected curvature, seam wraparound, lap counting, no spline overshoot loops), bicycle kinematics and actuator chains, Stanley sign conventions and creep softening, and closed-loop scenario behaviour.

```
tests/test_path.py .........
tests/test_simulate.py ..........
tests/test_stanley.py ........
tests/test_vehicle.py .........

============================== 36 passed in 0.67s ==============================
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log): each mutant breaks exactly one safeguard and must be caught by at least one FAILING check (a crash is reported separately and does not count).

```
baseline: all checks pass
  M1   cross-track sign flipped (steers away from path)     caught      failing: S01, S03, S02, S04, E04
  M2   heading term sign flipped                            caught      failing: S01, S03, S02, S04, E04
  M3   k_gain 10x too high (1.0 -> 10.0 1/s)                caught      failing: E02
  M4   tracker seam wraparound clamped                      caught      failing: S03
  M5   steering rate limit removed                          caught      failing: E03
  M6   cross-track at rear axle (control point wrong)       caught      failing: S01, S03, S02, S04, E04
  M7   k_soft removed (creep slam to 90 deg)                caught      failing: E02
  M8   control point at half wheelbase                      caught      failing: S01, S03, S04, E04
  M9   heading wraparound naive fmod (pre-fix bug)          caught      failing: S01, S03, S02, E04

9/9 mutants caught
```

### Figures

| Figure | Shows |
|---|---|
| `docs/img/warehouse_route.png` | the mapped circuit with tangent quivers and the AGV trace |
| `docs/img/errors_vs_arclength.png` | cross-track and heading error against arc position over the lap |
| `docs/img/steering_profile.png` | commanded vs achieved steering with the 35 deg limits |
| `docs/img/convergence_envelope.png` | cross-track convergence from six initial offsets |
| `docs/img/corner_detail.png` | zoom on the 2.64 m radius pillar detour |

## Project layout

```
agv_stanley/path.py        waypoints -> centripetal spline -> arc table -> lap-aware tracker
agv_stanley/vehicle.py     kinematic bicycle + drive/steering actuator chains (RK4)
agv_stanley/stanley.py     the steering law, heading wrap, creep softening
agv_stanley/simulate.py    closed-loop scenarios (circuit, offsets, slip kick)
main.py                    11-check validation, metrics, figures
tools/negative_gate.py     9 mutants vs the checks
tests/                     36 pytest unit/regression tests
docs/                      logs (pytest, main_py, negative_gate) + figures
```

*(simulated, open source)*
