# Acceptance checks

- Operating point, slopes, added ramp and modulator gain match hand calculations.
- The power stage matches the circuit's impedances at several frequencies.
- The closed loop matches the switching simulation in size and phase from 500 Hz to 12 kHz.
- Margins use the worst of all crossings, including a case with three.
- The switching simulation stays steady below the calculated gain margin and loses control above it.
- Without the added ramp, the current alternates from cycle to cycle.
- The load step agrees between the two models.
- Bad and missing settings are refused.
- Nineteen planted faults are each caught by a test.
