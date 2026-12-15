# Model and engineering limits

## Average-value converter and control

The input is a 500 kV AC positive-sequence phase set. A transformer turns ratio maps it to a synthetic converter-secondary line-to-line voltage. The unbalance case applies a symmetric phase angle skew (`A=0°`, `B=-120°+d`, `C=120°-d`) and calculates positive and negative sequence components. The rectifier and inverter are represented by two series-connected six-pulse average voltage equations using `Vd = 1.35 VLL cos(alpha)` and an ideal fixed commutation-drop term. The inverter counter-voltage uses the configured extinction angle. DC current follows `L dI/dt = Vrect - Vinv - R I`; power is `Vrect * I` with kV·kA = MW.

A filtered active-power error drives a PI loop that lowers rectifier alpha when power is below target. Alpha is clamped to configured bounds, and conditional integration limits windup at saturation. The 20° phase-angle skew produces a synthetic negative-sequence component; the controller tracks through the disturbance in the example. The 30° case exceeds this chosen operating envelope: alpha reaches its lower limit, DC current collapses, and the simulator reports zero post-disturbance transfer. That failure is intentional evidence that this controller/configuration cannot recover every severe unbalance.

The firing table idealizes twelve gate events per electrical cycle: six events for each bridge, interleaved by 30°. It is generated from the final alpha after the average simulation. It is not a valve-level switching waveform.

## Excluded phenomena

This is not a detailed electromagnetic transient model. It omits valve commutation overlap and failures, transformer leakage networks, harmonics and filters, control/protection interactions, DC faults, smoothing-reactor saturation, AC short-circuit ratio/stability, PLL synchronization, tap changers, firing pulse hardware, detailed converter transformer phase shifts, and AC network dynamics. The phase sequence is synthetic and not a solved AC power flow. Gains, ratings, fixed drops, and phase disturbance cases are illustrative. Results do not establish stability, equipment capability, grid-code compliance, or a safe control design.

IEEE and CIGRE materials describe broader planning and converter-system concerns. This project uses them as references only; no standards-compliance claim is made.
