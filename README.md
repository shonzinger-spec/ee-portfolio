# Electrical engineering portfolio

**Shon Zinger** · Electrical Engineering, York University

**[Open Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/)** · [Browse by field](#browse-by-field) · [Verification notes](#verification-notes) · [Embedded C libraries](#embedded-c-libraries)

## Start here

Each project starts with an engineering question and walks through the inputs, the method and how to interpret the result. Open a project for the code and test evidence, or use Signal Lab to follow a run.

| Question | Project | What to look for |
| --- | --- | --- |
| Why does a power supply dip when demand rises? | [12 V to 5 V converter](02-sync-buck/) | Compare the voltage drop at 30 ms with the recovery that follows. |
| How can two rotating joints draw a straight line? | [SCARA robot](94-scara-kinematics/) | Follow the tool path while the shoulder and elbow change speed. |
| Can one flipped bit change a circuit’s answer? | [Redundant logic](72-fpga-tmr-seu/) | Compare the damaged copy with the majority vote. |
| How do you spot a missed heartbeat? | [ECG detector](10-ecg-qrs/) | Match each detection to a known beat in a synthetic recording. |

[Browse all 206 projects by field](#browse-by-field)

**Interactive 3D models**

Choose a preview to open Signal Lab. Drag to rotate, zoom in or use the arrow keys. Pause the signal and move the time slider to inspect the same instant in 3D. The library marks all 96 spatial views with **3D**. Board layouts stay fixed during playback.

<table>
<tr>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#94"><img src="docs/previews/scara.png" alt="SCARA robot" width="440"><br><strong>SCARA robot ↗</strong></a><br>Follow the tool through three waypoints.</td>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#02"><img src="docs/previews/buck.png" alt="Buck converter" width="440"><br><strong>Buck converter ↗</strong></a><br>Inspect both sides of the KiCad layout.</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#216"><img src="docs/previews/coverage.png" alt="Indoor RF coverage" width="440"><br><strong>Indoor RF coverage ↗</strong></a><br>Find signal dips across the room.</td>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#204"><img src="docs/previews/delta.png" alt="Delta robot" width="440"><br><strong>Delta robot ↗</strong></a><br>Compare joint loads during a pick.</td>
</tr>
</table>

## Signal previews


Choose a waveform to open its controls. [Signal Lab](https://shonzinger-spec.github.io/ee-portfolio/) has 201 interactive previews. Steer an antenna beam, change the load on a converter or pause a processor clock. All results come from software models or synthetic data.

<table>
<tr>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#02"><img src="docs/motion/02.gif" alt="02 · Synchronous buck converter" width="440"></a><br>Compare voltage dips at different loads.<br><a href="https://shonzinger-spec.github.io/ee-portfolio/#02"><strong>Open controls ↗</strong></a> · <a href="02-sync-buck/">Project files</a></td>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#86"><img src="docs/motion/86.gif" alt="86 · FMCW radar" width="440"></a><br>Move a radar target and watch the beat frequency change.<br><a href="https://shonzinger-spec.github.io/ee-portfolio/#86"><strong>Open controls ↗</strong></a> · <a href="86-fmcw-range-doppler/">Project files</a></td>
</tr>
<tr>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#10"><img src="docs/motion/10.gif" alt="10 · ECG beat detection" width="440"></a><br>Change the simulated heart rate and compare peak spacing.<br><a href="https://shonzinger-spec.github.io/ee-portfolio/#10"><strong>Open controls ↗</strong></a> · <a href="10-ecg-qrs/">Project files</a></td>
<td width="50%" valign="top"><a href="https://shonzinger-spec.github.io/ee-portfolio/#42"><img src="docs/motion/42.gif" alt="42 · RISC pipeline timing" width="440"></a><br>Step through the clock, stalls and branch signals.<br><a href="https://shonzinger-spec.github.io/ee-portfolio/#42"><strong>Open controls ↗</strong></a> · <a href="42-risc8-core/">Project files</a></td>
</tr>
</table>

<details>
<summary>More starting points in plain language</summary>

- 01 - [A small meter that shows how much power a gadget draws](01-smart-power-node/)
- 02 - [A power converter that steps 12 V down to 5 V, controlled by software](02-sync-buck/)
- 03 - [A program that draws a motor start/stop wiring diagram from a parts list](03-ladder-dxf/)
- 04 - [The protection circuit and firmware for a four-cell lithium-ion battery pack](04-smart-bms-sim/)
- 05 - [A brushless motor controller, tested against a software model of the motor](05-bldc-hil-sim/)
- 06 - [The signal processing of a fingertip blood-oxygen sensor, tested on synthetic signals](06-ppg-spo2/)
- 07 - [A risk calculator for a hypothetical insulin pump, using fault trees and Monte Carlo](07-fault-tree-risk/)
- 08 - [The signal processing of an automatic arm blood-pressure cuff, tested on synthetic subjects](08-nibp-oscillometric/)
- 09 - [A muscle-fatigue meter that reads the EMG spectrum of a simulated sustained contraction](09-emg-fatigue/)
- 13 - [A UART packetizer that frames bytes, checks the CRC, and recovers after a damaged message](13-uart-packetizer/)
- 15 - [A relaxation meter that reads the alpha rhythm of a simulated EEG and withholds the verdict when the signal is untrustworthy](15-eeg-alpha/)
- 16 - [The audio path of a hearing aid: seven bands that raise whispers and hold down slams within a latency budget](16-hearingaid/)
- 29 - [A synthetic Class-D amplifier model that tracks switching losses and temperature feedback](29-class-d-loss-thermal/)

</details>

## Browse by field

The galleries show full project figures. Each animated preview links to a live calculation or a recorded run with playback, zoom and sample readings. The ladder generator produces a schematic, and the four C libraries below use host tests.

| Gallery | Projects | Examples |
| :--- | ---: | :--- |
| [Circuits and power electronics](gallery/power.md) | 17 | [Shunt power meter](01-smart-power-node/) · [Motor starter schematic](03-ladder-dxf/) · [Six-step BLDC drive](05-bldc-hil-sim/) |
| [Biomedical signals and audio](gallery/signals.md) | 21 | [Pulse oximetry](06-ppg-spo2/) · [Oscillometric cuff pressure](08-nibp-oscillometric/) · [EMG muscle fatigue](09-emg-fatigue/) |
| [Grid studies and renewable energy](gallery/grid.md) | 25 | [Solar curtailment on a 33-bus feeder](27-pypsa/) · [Wind generator vector control](172-dfig-vector-control/) |
| [Digital logic and semiconductor design](gallery/digital.md) | 28 | [I²C multi-master arbitration](46-i2c-multimaster/) · [SRAM stability](108-sram-snm/) |
| [Electric vehicles and rail](gallery/transport.md) | 22 | [Regenerative braking](52-ev-regen-estimator/) · [Rail axle counter](170-rail-axle-counter/) |
| [RF, optics and wireless](gallery/rf.md) | 22 | [Smith chart matching](28-rf-smith-plotter/) · [Phased array beam pattern](82-5g-beamforming-array/) |
| [Robotics and feedback control](gallery/control.md) | 25 | [SCARA tool path](94-scara-kinematics/) · [Lorenz attractor control](150-lorenz-lyapunov-control/) |
| [Embedded systems and automation](gallery/embedded.md) | 13 | [CAN arbitration](12-can-simulator/) · [UART frame recovery](13-uart-packetizer/) |
| [Spacecraft and avionics](gallery/space.md) | 9 | [CubeSat detumbling](71-cubesat-bdot/) · [Orbital energy balance](76-leo-orbit-power-balance/) |
| [Data centers and plant systems](gallery/infrastructure.md) | 20 | [Busway temperature](68-busway-thermal-fd/) · [Predictive cooling](182-datacenter-cooling-mpc/) |

## Embedded C libraries

These projects demonstrate behavior through host tests. Open each project for the test commands and results.

- [18 · Memory pool](18-memory-pool/) — What happens when embedded software runs out of memory blocks?
- [112 · Flash translation layer](112-flash-ftl/) — How can flash storage change one logical block without losing its previous contents mid-write?
- [114 · FreeRTOS profiler](114-freertos-profiler/) — Which embedded task uses the most processor time or comes closest to exhausting its stack?
- [120 · Bootloader verifier](120-bootloader-verifier/) — What must a bootloader check before it accepts a firmware image?

## Verification notes

Tools vary by project. Each gallery links to the project folder with the relevant setup, assumptions and limitations.

<details>
<summary>Selected projects and verification results</summary>

| # | Project | What it shows | Verification |
|---|---|---|---|
| 01 | [Smart power-monitoring IoT node](01-smart-power-node/) | ESP32 + INA219 power monitor on a 5 V / 2 A rail with an SSD1306 display: 50 mOhm Kelvin shunt, register-level driver, two-task FreeRTOS firmware | main.py self-check, LTspice and ngspice 6/6, host test 33/33, KiCad ERC 0 errors, PCB DRC + schematic parity 0 violations (check_pcb.py 13/13), Wokwi live run |
| 02 | [Digital synchronous buck converter](02-sync-buck/) | 12 V to 5 V / 3 A, 200 kHz synchronous buck with discrete FETs, RC snubber and a digital PI loop in C (input and reference feed-forward, DPWM hysteresis, anti-windup, over-current latch) | main.py 59/59, LTspice vs ngspice cross-check, host test 19/19 + negative gate 4/4, KiCad ERC 0 errors |
| 03 | [Ladder-to-DXF schematic generator](03-ladder-dxf/) | NEMA/JIC motor-starter ladder drawn from a device list: automatic device tags, wire numbers and coil/contact cross-references, DXF for any CAD program, BOM and wire list in Excel | main.py self-check, pytest 22/22, ezdxf audit 0 errors |
| 04 | [Smart BMS simulator](04-smart-bms-sim/) | 4S Li-ion pack: equivalent-circuit and thermal-runaway cell model, BMS firmware in C with OV/UV/OCD/SCD/temperature protection, coulomb-counting SoC, passive balancing and a cell-level end of charge | main.py 30/30, host test 34/34 + negative gate 6/6, ngspice 128 corners, KiCad ERC 0 errors |
| 05 | [BLDC motor controller, hardware-in-the-loop](05-bldc-hil-sim/) | 24 V BLDC with Hall 6-step commutation: timer-interrupt PWM in C with firmware dead-time insertion, cascaded speed/current PI on a sampled DC-link shunt, over-current/Hall/stall protection, run against a switch-level inverter and motor model | main.py 26/26, host test 33/33 + negative gate 7/7, ngspice dead-time sweep and full inverter (within 1.5 % of the plant), KiCad ERC 0 errors |
| 06 | [PPG pulse-oximetry engine](06-ppg-spo2/) | Red/IR photoplethysmography DSP in Python: synthetic signals with room-light flicker and motion, ambient subtraction, AC/DC filters, beat tracking with quality checks, ratio-of-ratios calibration fitted on one synthetic desaturation cohort and tested on another, SpO2 and pulse rate with status flags | main.py 28/28, pytest 47/47, negative gate 10/15 (the five overlapping motion checks are caught together), A_rms 1.34 % on 10 held-out synthetic subjects (ISO 80601-2-61 limit 4.0 %) |
| 07 | [Fault tree and Monte Carlo risk simulator](07-fault-tree-risk/) | ISO 14971 style quantitative risk analysis of a hypothetical insulin pump in Python: fault tree with vote gates and common cause, exact BDD probabilities, drift / wear-out / latent-fault models, Monte Carlo of component state transitions for hazard rates and MTBF, risk evaluation before and after one risk control | main.py 23/23, pytest 68/68, negative gate 15/15, Monte Carlo cross-checked against analytic and Markov results (MTBF 12901 h exact vs 12878 h simulated) |
| 08 | [Oscillometric blood-pressure (NIBP) analyzer](08-nibp-oscillometric/) | The signal processing of an automated arm cuff in Python: synthetic cuff pneumatics and arterial physiology with respiration and ectopy, median baseline + 0.5-8 Hz band-pass + Hilbert envelope, Maximum-Oscillation-Amplitude readings with characteristic ratios fitted on one synthetic cohort and tested on a held-out one, and a safety state machine (overpressure stop, leak/kink aborts, re-inflation) whose status flags withhold readings instead of guessing | main.py 27/27, pytest 70/70, negative gate 7/7, held-out cohort of 85 synthetic subjects mean +1.65 / +0.85 / +0.27 mmHg, SD 6.48 / 6.07 / 6.53 mmHg (SBP/MAP/DBP; ISO 81060-2 shape limits 5 / 8) |
| 09 | [EMG muscle-fatigue monitor](09-emg-fatigue/) | Surface-EMG fatigue estimation in Python: a synthetic motor-unit pool whose conduction velocity falls with a dose-response fatigue law, driving a 6-channel electrode array under a force servo to exhaustion; STFT-based MNF/MDF tracking with a Theil-Sen trend fatigue index and median array consensus, calibrated on one synthetic cohort and tested on a held-out one; quality gates (mains, artefact, ECG crosstalk, detachment, dropout, SNR, agreement) that flag or withhold the verdict | main.py 37/37, pytest 106/106, negative gate 8/8, held-out cohort of 20 synthetic subjects mean -0.0342, SD 0.0648 relative error (limits 0.08 / 0.20), dose-response Spearman rho 0.972 |
| 13 | [UART packetizer and CRC-32 data-link simulator](13-uart-packetizer/) | C99 byte-stream framing with explicit start/end markers, canonical reserved-byte escaping, little-endian sequence/length/CRC fields, a bounded incremental parser, and recovery after corrupted or truncated frames | main.py 16/16, pytest 42/42, negative gate 10/10, CRC-32/ISO-HDLC check 0xCBF43926, ASan/UBSan fuzz 1000000 bytes |
| 15 | [EEG alpha-wave neurofeedback isolator](15-eeg-alpha/) | Real-time alpha-rhythm detection in Python: a synthetic 10-electrode (10-20 subset) cortex with Berger-effect alpha reactivity, 1/f background, blink artefacts and hardware faults, read by a strictly causal chain of 50/60 Hz notches, an order-8 Butterworth 8-12 Hz band-pass (-50 dB at the theta edge), a rolling-RMS envelope with posterior-weighted fusion, quality gates (blink storm, dead electrode, rails, drift, pop, mains, drowsiness) that withhold the verdict, and a dwell + hysteresis alert against a Youden-calibrated threshold fitted on one synthetic cohort and frozen before the held-out one | main.py 32/32, pytest 64/64, negative gate 8/8, held-out cohort of 12 synthetic sessions detection 82.2% / false alarm 4.5% (limits 70% / 10%), rates holding at 30/60/120 s sessions, alert onset 2.65 s inside a 2.83 s latency budget |
| 16 | [Hearing-aid multi-band dynamic range compressor](16-hearingaid/) | Hearing-aid audio DSP in Python: mono 16 kHz synthetic audio split by a seven-band Linkwitz-Riley crossover tree, per-band look-ahead envelopes, soft-knee 2:1 compression with attack/release smoothing and NAL-R-style prescription gains, followed by a look-ahead output limiter and explicit fault flags | main.py 28/28, pytest 70/70, negative gate 8/8, crossover power-sum error 9.77e-14, measured compression ratio 2.00:1, worst latency 4.81 ms within a 7.82 ms budget, whisper gain up to +16.6 dB and impulse peak held at 0.8913 |
| 141 | [DICOM-shaped spatial filter and PHI scrubber](141-dicom/) | Synthetic 2-D CT/MRI-shaped image enhancement in Python: hand-written 2-D convolution, separable Gaussian smoothing, Sobel gradients and bone-side sharpening, plus a default-deny scrubber for a DICOM-shaped metadata dictionary with keyed HMAC pseudonymization | main.py 25/25, pytest 50/50, negative gate 6/6, Gaussian kernel sum error 1.11e-16, separable-vs-2-D convolution error 8.88e-15, CT tissue PSNR +13.813 dB with whole-slice -16.495 dB edge cost, 0 px edge-centroid shift, 13 PHI/private tags removed and 0 PHI survivors |
| 27 | [IEEE 33-bus renewable dispatch study](27-pypsa/) | PyPSA-based 24-hour linear-OPF study of the Baran-Wu radial feeder: solar/wind profiles, thermal line limits and battery storage model with throughput degradation; validated with 26 checks, 70 tests, 6 negative-gate mutants, branch-aligned I^2R loss estimates and scenario energy/cost residuals | main.py 26/26, pytest 70/70, negative gate 6/6, scenario S3 penetration 1.01807, BESS savings 166.421 USD, branch-1 peak loss 10.982 kW |
| 29 | [Synthetic Class-D half-bridge loss and thermal calculator](29-class-d-loss-thermal/) | Deterministic three-level half-bridge PWM with symmetric split rails, an RK4 LC/ESR output filter, duty-weighted MOSFET conduction, explicit gate, `Eoss`, and output-capacitance losses, an inductor core-loss proxy, an independent source-side energy ledger, and temperature-dependent thermal feedback (simulated, open source) | main.py 39/39, pytest 54 passed, negative gate 16/16, simulated output power 16.114522377288232 W, simulated efficiency 70.48426481100705%, filter residual 0.00031919314923094564% |

</details>

[Back to top](#electrical-engineering-portfolio) · [MIT license](LICENSE)

Author: Shon Zinger. Claude assisted with project development. Codex assisted with the gallery and plot verification.
