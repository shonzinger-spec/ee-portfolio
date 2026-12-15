# Prompt 100 specification

Implement a Python multi-axis path planner that takes configured machine axes and an arbitrary polyline of coordinate waypoints. Quantize absolute positions to integer steps, use DDA error accumulation to distribute simultaneous axis pulses for each straight-line segment, assign signed direction values, and time-stamp master ticks using a speed profile constrained by requested feed, machine feed, path acceleration, and per-axis maximum speed. Enforce workspace travel limits and reach exact quantized endpoints.

Outputs include pulse-event CSV, a JSON summary with segment durations/final position quantization, and a step-position plot. Units are consistent user coordinates per second, with per-axis steps per coordinate unit. Each segment is rest-to-rest; corners do not blend. The output is not wired to real drives.
