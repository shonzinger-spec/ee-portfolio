# Plant and controller model

Tank levels `h1`, `h2` obey volume balances for constant cross-sectional areas `A1`, `A2`:

`A1 dh1/dt = qin - q12`

`A2 dh2/dt = q12 - qout`

Intertank flow is signed gravity-head flow: `q12=K12 sign(h1-h2) sqrt(|h1-h2|)`. Tank 2 discharges to a fixed-pressure outlet through `qout=Kout sqrt(max(h2,0))`. The nonlinear inlet valve is `qin=Qmax u sqrt(max((Hs-h1)/Hs,0))`, where `u` is normalized opening and `Hs` is the scheduled supply head. Valve position follows a first-order lag `du/dt=(u_command-u)/tau` and is bounded to `[0,1]`. Tank levels are bounded to `[0,Hmax]` with outward derivatives clipped at the limits. Inflow that a full first tank cannot hold is added up as spilled. The second tank cannot overflow, because it is filled from the first.

The flow PI executes every integration step (`dt=0.01 s` in the example); the level PID updates every `0.20 s`, a 20:1 update-rate ratio. The level PID output is a flow setpoint and includes a simple model feed-forward term `Kout sqrt(h2_setpoint)` plus proportional/integral/filtered derivative trim. `outlet_estimate_factor` makes the controller's `Kout` differ from the real one. The integral learns only while the error is at most 10 mm; otherwise it would build up during every large move and cause overshoot. Both loops use saturation and conditional integration to reduce integral windup. The steady state for a level `h2` needs `q=Kout sqrt(h2)`, `h1=h2+(q/K12)²` and a valve opening below 1. The program warns when a scheduled level fails this.

The setpoint schedules and supply-head changes are deterministic test inputs.

The equations and loop arrangement follow common coupled-tank mass balance and flow-inner/level-outer cascade concepts. Parameters and gains in this repository are illustrative only; they have not been identified from equipment or subjected to formal stability analysis. The model omits density and temperature variation, pipe fluid inertance, pump curves, transient pressure dynamics, cavitation, sensor quantization, deadbands, stiction, valve hysteresis, actuator rate limits, faults, and equipment limits. It does not establish stability for other parameters or real equipment and does not connect to or control a process.

References:

- [Siemens application example: basic principles of cascade control](https://support.industry.siemens.com/cs/attachments/43033319/43033319_cascadectrl_PCS_7_V100_DOC_V3_0_en.pdf#page=5): outer/master output is the inner/slave setpoint; the inner dynamics should be faster.
- [Coupled two-tank hydraulic model and mass-balance equations](https://www.mdpi.com/2673-9909/6/9/151): describes nonlinear square-root head relations and coupled-tank mass balance.
- [Cascade level using flow lab manual](https://www.lbrce.ac.in/EIE-LAB%20DETAILS/PCI%20LAB-MANUAL%282%29Student.pdf#page=65): flow as inner loop and level as outer loop.
