# Prompt 94 specification

Create a Python SCARA arm forward/inverse kinematics calculator and Cartesian waypoint path tracker. Model two planar revolute joints and one vertical prismatic joint. Forward kinematics calculate tool position from joint coordinates using homogeneous transformations; inverse kinematics map Cartesian x/y/z targets to theta1, theta2, and slide displacement. Return both elbow branches where reachable, enforce workspace and joint limits, and flag singular configurations. Track a time-parameterized piecewise-linear Cartesian path by sampling its waypoints and reporting coordinated joint targets.

Artifacts are a CSV of requested and reconstructed poses plus joint states, JSON summary with residual and path diagnostics, and graphical plots. Coordinates and link lengths use meters; angles use radians; time uses seconds. Output explicitly describes model limits. This is a kinematic simulation rather than a dynamic closed-loop control or hardware system.
