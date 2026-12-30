#!/usr/bin/env bash
# Remove one safety rule at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import signal, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "src/pump_controller.c").read_text()
trip = "    controller->run_released = false;\n    controller->outputs.motor_enable = false;\n    controller->outputs.clamp_closed = true;"
mutants = {
    "motor stays on after a trip": (trip, trip.replace("motor_enable = false", "motor_enable = true")),
    "clamp stays open after a trip": (trip, trip.replace("clamp_closed = true", "clamp_closed = false")),
    "bubble A ignored": ("frame->bubble_a || frame->bubble_b", "frame->bubble_b"),
    "leak ignored": ("if (frame->leak_detected)", "if (0)"),
    "watchdog input ignored": ("if (!frame->watchdog_ok)", "if (0)"),
    "old sensor data accepted": ("frame->sensor_age_ms > controller->config.sensor_stale_limit_ms", "0"),
    "age limit excluded": ("frame->sensor_age_ms > controller", "frame->sensor_age_ms >= controller"),
    "high pressure A ignored": ("frame->pressure_a_counts > controller->config.pressure_max_counts", "0"),
    "high pressure B ignored": ("frame->pressure_b_counts > controller->config.pressure_max_counts", "0"),
    "low pressure B ignored": ("frame->pressure_b_counts < controller->config.pressure_min_counts", "0"),
    "disagreement ignored": ("difference > controller->config.pressure_disagreement_counts", "0"),
    "missing sensors accepted": ("(frame->valid_mask & PUMP_SENSOR_ALL) != PUMP_SENSOR_ALL", "0"),
    "unknown mask bits accepted": ("(frame->valid_mask & (uint8_t)~PUMP_SENSOR_ALL) != 0u", "0"),
    "missed task ignored": ("controller->state == PUMP_STATE_RUN && step_missed", "0"),
    "reset wait spans gaps": ("        if (step_missed) {\n", "        if (0) {\n"),
    "reset with unsafe sensors": ("            frame_sensors_safe(controller, frame, &fault)) {", "            1) {"),
    "reset while run requested": (" && !frame->run_request &&", " &&"),
    "held reset accepted": ("if (controller->reset_released && frame", "if (frame"),
    "run starts at power-up": ("if (frame->run_request && controller->run_released)", "if (frame->run_request)"),
    "run request during a gap accepted": ("controller->run_released = false; /* require", "; /* require"),
}
with tempfile.TemporaryDirectory() as tmp:
    def run(text):
        (Path(tmp) / "pump.c").write_text(text)
        exe = str(Path(tmp) / "pump")
        subprocess.run(["cc", "-std=c11", "-w", f"-I{root / 'include'}", f"{tmp}/pump.c",
                        str(root / "tests/test_pump_controller.c"), "-o", exe], check=True)
        return subprocess.run([exe], capture_output=True).returncode
    if run(source):
        sys.exit("FAIL: tests fail before any mutation")
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        if run(source.replace(old, new)) != -signal.SIGABRT:
            sys.exit(f"FAIL: mutant survived: {name}")
        print("CAUGHT", name)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
