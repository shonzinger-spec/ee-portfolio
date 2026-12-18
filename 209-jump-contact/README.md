# Robotic leg takeoff and landing

## In plain words

**When does the foot leave the ground and how hard does it land?**

1. Extend a telescoping leg for one short push and allow the body to coast under gravity.
2. Compute unilateral contact from extension and velocity, clamping the support force to prevent ground adhesion.
3. Compare flight height and the compression that follows touchdown. The longer push raised the apex by 27 cm and increased peak contact force by about 177 N.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#209)** · [Run data](../docs/data/209.json)

[![Robotic leg takeoff and landing](../docs/motion/209.gif)](https://shonzinger.com/lab/#209)

The two-link illustration follows hip and foot heights. The bend is derived from equal link lengths.

## Reading the experiment

The horizontal axis is time (s). The plotted series are Hip, Foot (m). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | apex m | peak contact N |
| --- | ---: | ---: |
| 0.12 m extension | 0.797911 | 291.391 |
| 0.22 m extension | 1.07101 | 468.803 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `max(foot)>.01 and min(loads)==0 and min(h)>0`

## Scope

Vertical point mass and massless leg omit lateral balance, joints and motor limits. This is an educational model for study 209.
