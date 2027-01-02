# Model and claim boundary

For each frequency, each capacitor branch is a series RLC impedance

`Z_k = ESR_k + j(2πf(ESL_k + L_mount,k) - 1/(2πf C_k))`.

`count` identical capacitors are modeled as parallel copies, so the branch impedance is divided by that count. The plane is another series RLC branch, using plane ESR, loop inductance, and an equivalent interplane capacitance. The regulator, if given, is a series resistance and inductance. Total impedance is `Z_total = 1 / Σ(1/Z_branch)`. This captures lumped series resonance and potential parallel anti-resonance between branches.

The logarithmic sweep has 200 samples per decade by default and ends at 1 GHz or earlier. A maximum counts as a peak if it rises at least `peak_prominence_db` above the higher of the two valleys beside it. Its exact place and height are then found between the samples. For each peak the summary names the path with the strongest inductive current and the one with the strongest capacitive current; these two exchange energy there.

Ranges above the target are bounded where the impedance equals the target. The peaks are added to the sweep first, so that a narrow one is not lost.

## Scope

No PCB geometry, plane cavity modes, frequency-dependent dielectric/conductor loss, regulator control loop, IC package/die model, capacitor bias derating, tolerance, mutual coupling, or S-parameter data is included. Layer strings are labels for reporting and do not change the calculation. Values must come from the actual board/component models before interpreting a result. The synthetic target is illustrative only. This tool cannot prove a board meets an impedance mask or EMI/PI requirements.
