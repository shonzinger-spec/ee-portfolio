# SCARA kinematics and Cartesian path tracker (simulated, open source)

## In plain words

**How can a robot draw a straight line when both of its arms rotate?**

1. The planner calculates intermediate points between the requested tool positions. For each point it uses the two arm lengths to find a shoulder and elbow angle on the chosen elbow branch.
2. The vertical slide sets the tool height. The program then runs the geometry in the opposite direction to reconstruct the tip from those joint commands.
3. The distance between requested and reconstructed points checks the geometry. A physical motor could add tracking error beyond this calculation.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#94)** · [View the source code](scara/__main__.py)

The 350 mm and 250 mm links follow the recorded joint angles. The tool follows the slide waypoints.

[![SCARA tool path · Joint 1 and Joint 2 · Time (s)](../docs/motion/94.gif)](https://shonzinger-spec.github.io/ee-portfolio/#94)

**Reading the results**

Follow the two angle traces while comparing them with the Cartesian path below. A straight segment at the tool can require both motors to change speed. The reconstruction error measures the geometry calculation separately from any motor dynamics.

## Implementation

Prompt 94: a three-axis SCARA position-kinematics tool with a homogeneous-transform forward model, closed-form inverse kinematics for elbow-up and elbow-down configurations, and a Cartesian waypoint tracker that emits joint targets on a chosen elbow branch. The CLI writes CSV targets with forward-kinematics residuals, a JSON summary, and Cartesian/joint plots.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Cartesian path](docs/img/cartesian_path.png)

![Joint targets](docs/img/joint_targets.png)

## Run

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/scara-mpl PYTHONPATH=. python -m scara --output output
MPLCONFIGDIR=/tmp/scara-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

The example geometry uses 0.35 m and 0.25 m links, a 0.45 m base height, and a 0–0.30 m prismatic slide. Every waypoint is sampled, including those between sample periods. The shoulder angle stays continuous, and a path that would need it to pass a joint limit is rejected. The summary reports peak joint rates and counts samples close to full stretch or fold, where joint speeds rise sharply. Edit [examples/path.json](examples/path.json) or pass another input with `--input`. `--sample-period` sets the Cartesian sample interval.

This is a simulated position-kinematics model. Cartesian segments are linear and can create joint velocity discontinuities at waypoints. It omits dynamic, torque, collision, controller, and hardware behavior. See [model notes](docs/model.md), [test plan](docs/test-plan.md), [verification evidence](docs/verification.log), and [review record](OPUS_REVIEW_REQUIRED.md).
