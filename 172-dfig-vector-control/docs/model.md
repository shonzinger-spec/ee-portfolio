# DFIG dq model and control

The simulator uses a synchronous frame and the coupled flux equations

`psi_s = L_s i_s + L_m i_r`, `psi_r = L_m i_s + L_r i_r`.

At each sample the 2×2 inductance matrix is inverted to recover stator and rotor currents. Stator flux is integrated from `dpsi_s/dt = v_s - R_s i_s - omega_s J psi_s`; rotor-current state updates are limited by the rotor voltage needed from `v_r = R_r i_r + L_sigma d(i_r)/dt - omega_slip J psi_r + (L_m/L_s)d(psi_s)/dt`. The controller rotates quantities into a frame aligned with measured stator flux. Algebraic P/Q current references are corrected by separate active and reactive PI loops, followed by a rotor-current loop and a vector voltage limit.

The turbine uses a bounded synthetic Cp(lambda) curve, gearbox ratio, and a lumped rotor inertia. Electromagnetic torque and turbine torque update rotor speed. Generated stator power is reported with sign positive outward from the machine.

## Limits

The current regulator is represented as a commanded current derivative with a corresponding required rotor-voltage vector; it is not a switching converter or hardware controller. The model omits DC-link and grid-side converter dynamics, pitch control, drivetrain torsion, saturation, temperature, unbalanced faults, crowbar protection, and validated parameter identification. Voltage/current limiting can cause power-reference tracking error. The wind profile and machine values are illustrative and do not establish grid-code compliance or turbine performance.
