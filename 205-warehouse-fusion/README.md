# Warehouse robot localization

## In plain words

**Can a robot stay on a rectangular route when its position sensor drops out?**

1. Move around an aisle loop while accumulating wheel scale error and lateral noise.
2. Fuse the odometry with intermittent absolute fixes using a two-state Kalman update.
3. Compare worst-case drift through a blocked aisle with the fully observed route. Missing fixes nearly tripled peak position error even though the final position recovered.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#205)** · [Run data](../docs/data/205.json)

[![Warehouse robot localization](../docs/motion/205.gif)](https://shonzinger.com/lab/#205)

The robot follows the fused warehouse path. Switch scenarios to see the effect of missing fixes.

## Reading the experiment

The horizontal axis is time (s). The plotted series are East, North (m). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak m | closing error m |
| --- | ---: | ---: |
| Regular fixes | 0.131921 | 0.0810533 |
| Blocked aisle | 0.373687 | 0.0810517 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `err[-1]<.15 and max(err)<.6`

## Scope

Absolute fixes stand in for a localization front end. Heading is assumed known. This is an educational model for study 205.
