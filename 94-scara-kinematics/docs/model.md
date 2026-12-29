# Kinematic model

The robot has two horizontal revolute joints with link lengths `L1`, `L2` and a vertical prismatic slide `q3`. Joint angles are in radians; lengths are in meters. The base origin has height `z0`. The forward transform is `T=Rz(theta1) Tx(L1) Rz(theta2) Tx(L2) Tz(z0+q3)`, resulting in:

`x=L1 cos(theta1)+L2 cos(theta1+theta2)`

`y=L1 sin(theta1)+L2 sin(theta1+theta2)`

`z=z0+q3`, with tool yaw `theta1+theta2`.

For inverse kinematics, `c2=(x²+y²-L1²-L2²)/(2L1L2)`. The two branches use `s2=±sqrt(1-c2²)`, `theta2=atan2(s2,c2)`, and `theta1=atan2(y,x)-atan2(L2 s2,L1+L2 c2)`. The requested height gives `q3=z-z0`. A target outside the planar annulus or any selected branch outside configured joint limits raises an error. At full extension/folding, the two branches merge and the planar Jacobian is singular; the solver flags that condition using `abs(sin(theta2))`. The path tracker also counts samples with `abs(sin(theta2)) < 0.05` as near-singular.

`theta1` can be shifted by whole turns. The solver picks the value inside the joint limits closest to the previous sample. If the only valid value is more than half a turn away, the path is rejected.

The path tracker uses piecewise-linear Cartesian interpolation with fixed segment durations and samples analytic IK at each sample period and at every waypoint. It keeps the selected elbow branch throughout and reports forward/inverse position residuals. It does not enforce joint velocity/acceleration bounds. At Cartesian waypoint corners, a piecewise-linear reference has a velocity discontinuity unless adjacent segments are collinear and matched in speed. This is a position target generator, not a closed-loop controller; it excludes arm dynamics, payload, torque, collision, obstacles, actuator saturation, sensing, latency, and safety functions. Singular paths may be numerically sensitive even when position residuals are small. No physical robot was simulated or controlled.

References:

- [SCARA robot kinematic model and inverse branches, thesis section 3.1](https://espace.rmc.ca/jspui/bitstream/11264/942/1/HYBRID%20FORCE-POSITION%20CONTROL%20OF%20A%204-DOF%20SCARA%20MANIPULATOR%20%2827%20October%202022%29.pdf#page=46).
- [Two-link SCARA forward/inverse kinematics equations](https://www.mmscience.eu/journal/issues/october-2025/articles/kinematic-analysis-and-trajectory-planning-of-a-two-link-scara-robot).
- [NPTEL SCARA robot lecture](https://archive.nptel.ac.in/content/storage2/courses/112108093/module3/lecture.pdf#page=46), noting two inverse solutions for a given Cartesian pose.
