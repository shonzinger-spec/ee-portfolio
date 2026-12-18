# Range-aided vehicle odometry

## In plain words

**How much can fixed beacons correct wheel drift on a bend?**

1. Drive a curved reference path with a biased wheel speed and a noisy yaw rate.
2. Propagate position, heading and their covariance, then linearize each range measurement at the predicted location.
3. Compare position error as the interval between beacon updates grows. Mean position error rose from roughly 7 cm to 20 cm with less frequent corrections.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#145)** · [Run data](../docs/data/145.json)

[![Range-aided vehicle odometry](../docs/motion/145.gif)](https://shonzinger.com/lab/#145)

The vehicle follows estimated east and north coordinates. The line shows its full trajectory.

## Reading the experiment

The horizontal axis is time (s). The plotted series are East, North (m). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | mean error m | peak error m |
| --- | ---: | ---: |
| Every 2 steps | 0.0744108 | 0.158208 |
| Every 25 steps | 0.19657 | 0.313997 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `min(np.linalg.eigvalsh(P))>0 and max(err)<2`

## Scope

Known beacon coordinates and independent Gaussian errors exclude multipath. This is an educational model for study 145.
