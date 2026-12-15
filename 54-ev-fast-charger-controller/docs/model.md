# Model and assumptions

## Simulated control path

The simulation has three cooperating pieces: a 216-cell pack plant, a BMS telemetry frame, and a charger controller. Frames carry a sequence number, timestamp, SOC, core temperature, maximum cell terminal/open-circuit voltage, and pack terminal voltage. CRC32, expected sequence, timestamp age, and SOC range are checked; a bad frame requests zero current for that step.

The BMS outer loop sets a 1C constant-current profile and intersects it with station current/power headroom, a maximum-cell-voltage CV taper, ohmic cell-voltage headroom, and the thermal protection profile. Thermal current limits are 100% below 45 °C, 75% from 45 °C to below 50 °C, 65% from 50 °C to below 55 °C, and zero at or above 55 °C. A 55 °C trip is latched for the charging session. The station inner current loop follows its target with first-order response and a slew limit.

The simulated cell OCV curve is linear with SOC, cell resistance is constant, cell mismatch is a fixed offset, and polarization is a first-order state. The pack thermal model is a single lumped capacitance/resistance. It does not model electrochemical kinetics, thermal gradients, cell aging, contactors, isolation monitoring, real CAN/PLC protocol encoding, power-converter switching, or real-time control latency. CRC32 is a teaching example and not a production communications or safety scheme.

## Limits and interpretation

The 800 V label denotes an architecture class; pack terminal voltage varies with SOC and can approach the simulated station voltage limit. All voltage/current/temperature behavior is synthetic and for software demonstration only. No equipment, battery, charging protocol, or safety certification is represented.

The checked-in `output/thermal_stress/` run uses a deliberately hotter initial core and a higher illustrative pack thermal resistance to exercise the 45 °C, 50 °C, and 55 °C paths. It is a software fault/protection scenario, not a characterization of a real pack.
