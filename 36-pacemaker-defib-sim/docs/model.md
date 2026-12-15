# Circuit model, evidence, and limits

The source begins with a 45 µF capacitor initialized to 4 kV, whose stored energy is `E = 1/2 C V² = 360 J`. It discharges through a 50 Ω source resistor. The voltage-controlled switch is a generic spark-gap/GDT proxy with a 650 V trigger and 2 Ω on-resistance. A 100 kΩ series isolation element limits current into the first idealized clamp pair. A second clamp pair, 1 kΩ input resistor, and 1 MΩ amplifier-input load model a protected sense pin. The transient run records source, clamp, and amplifier nodes.

This is a single-phase capacitor discharge, not a biphasic truncated exponential external-defibrillator waveform and not a standard-compliant test. The switch is instantaneous and has no arc recovery, hold current, statistical breakdown, or parasitic inductance. The clamps are generic diode proxies; no device ratings, pulse energy limits, junction currents, thermal effects, pacemaker front-end behavior, or patient connection are modeled. A safe amplifier-node voltage in this deck does not establish device safety.

IEC 60601-2-4 does not select one universal shock waveshape or delivered-energy value; commercial defibrillator waveforms differ. This project deliberately avoids claiming a standards waveform or compliance. See `docs/references.md`. Only qualified medical-device development and accredited test methods can support those claims.

## Opus review required

Review the stored-energy calculation, switch model and trigger behavior, clamp polarities, interpretation of measured pin voltage, and negative mutant that removes the silicon clamps. Check that the documentation accurately limits what this circuit demonstrates. Do not treat this as a real pacemaker-protection design.
