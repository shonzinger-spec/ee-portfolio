# State machine and boundaries

## Control states

- **IDLE**: motor disabled and clamp closed. A run request can be accepted only after a valid sensor frame passes all checks.
- **RUN**: pump enable is asserted and the clamp is released while each input frame remains safe.
- **SAFE_SHUTDOWN**: latched fault state. The motor output is false, the clamp output is true, and the alarm stays latched. Reset requires a reset request, no run request, and 500 ms of consecutive healthy input frames.

The transition check validates the complete sensor-validity mask, maximum sensor age, external watchdog indication, both bubble inputs, leak input, both abstract pressure readings, and pressure-channel disagreement. A fault is latched on the first detected unsafe frame. The missed-task watchdog trips when elapsed controller-step time exceeds its configured threshold. Unsigned tick subtraction supports normal 32-bit millisecond wraparound.

All pressure readings are synthetic 12-bit ADC counts. The example thresholds and disagreement bound are software fixtures, not physiological values, clinical alarm settings, or validated sensor limits. The periodic step should run every 10 ms for the example timing analysis; the host tests establish function-level state changes, not worst-case execution time or a hardware guarantee.

## Software integrity choices

The code uses fixed-size structs, explicit enums, no heap allocation, bounded integer inputs, strict compiler diagnostics, initialization to safe outputs, and a latched first-fault code. These are useful review practices but do not constitute MISRA-C compliance. The host interface does not provide an independent hardware watchdog, actuator feedback, redundant power, or a certified shutdown path.
