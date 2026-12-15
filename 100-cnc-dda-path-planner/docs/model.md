# Integer DDA and path timing model

For each line segment, convert each absolute endpoint to integer steps using nearest-integer rounding. Let the signed step delta for axis `i` be `di`, and let `N=max(|di|)`. The planner makes `N` synchronized master ticks. At each tick it adds `|di|` to that axis's error accumulator; if the accumulator is at least `N`, it subtracts `N` and emits one step pulse in the sign of `di`. This guarantees each axis receives exactly `|di|` pulses, the quantized endpoint is exact, and pulse placement follows the integer line interpolation within one step. Axis directions are attached to pulse events.

The quantized segment vector sets path distance. A per-segment scalar rest-to-rest speed profile is triangular for short moves or trapezoidal when feed is reached. Acceleration and cruise times are solved analytically. The feed ceiling is the minimum of requested feed, machine maximum, and each per-axis maximum speed divided by that axis's path direction ratio. DDA master-tick progress maps to path distance; the inverse acceleration/cruise equations provide event timestamps. Each segment begins and ends at rest, so abrupt corners do not require blending or cross-segment lookahead.

This is an offline pulse planner, not a real-time CNC controller. It assumes ideal pulse events and coordinate steps. It does not model electrical pulse width, direction setup/hold, drive timing, step loss, servo following error, torque limits, jerk, acceleration limits per axis, backlash, compliance, machine geometry, tool compensation, workpiece fixtures, collision detection, emergency stops, safety-rated hardware, or certification. Feed caps alone do not establish cutting performance or safety. The example does not control a real CNC machine.

References:

- [Koren, “Interpolator for a Computer Numerical Control System,” IEEE Transactions on Computers (1976)](https://websites.umich.edu/~ykoren/uploads/Interpolator_for_a_Computer_Numerical_Control_System.pdf#page=1), a CNC software interpolator and feed-rate reference.
- [CNC Machines: Interpolation Control and Drive, section on linear reference-pulse DDA](https://www.idc-online.com/technical_references/pdfs/mechanical_engineering/CNC_Machines_Interpolation_Control_and_Drive.pdf#page=4), describing DDA accumulation and multi-axis pulse rates.
- [Chang, “Generating Commands for Parametric Curve Motion Using Buffered DDA,” JSME International Journal, 2005](https://doi.org/10.1299/jsmec.48.785), discussing feed-rate preservation in buffered CNC DDA interpolation.
