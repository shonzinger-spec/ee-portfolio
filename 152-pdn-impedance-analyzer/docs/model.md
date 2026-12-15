# Model and claim boundary

For each frequency, each capacitor branch is a series RLC impedance

`Z_k = ESR_k + j(2πf(ESL_k + L_mount,k) - 1/(2πf C_k))`.

`count` identical capacitors are modeled as parallel copies, so the branch impedance is divided by that count. The plane is another series RLC branch, using plane ESR, loop inductance, and an equivalent interplane capacitance. Total impedance is `Z_total = 1 / Σ(1/Z_branch)`. This captures lumped series resonance and potential parallel anti-resonance between branches.

The logarithmic sweep has at least 200 samples per decade and ends at 1 GHz. A sampled local maximum is flagged if it exceeds the larger adjacent sample by 1 dB. Peak location and height depend on sweep resolution and this simple prominence rule; this is an engineering screening aid, not exact peak interpolation.

## Scope

No PCB geometry, plane cavity modes, frequency-dependent dielectric/conductor loss, VRM/control-loop impedance, IC package/die model, capacitor bias derating, tolerance, mutual coupling, or S-parameter data is included. Layer strings are labels for reporting and do not change the calculation. Values must come from the actual board/component models before interpreting a result. The synthetic target is illustrative only. This tool cannot prove a board meets an impedance mask or EMI/PI requirements.
