"""Virtual conveyor harness around the ST interpreter.

Runs sorter.st cycle by cycle (1 ms cycle) against scripted sensor
inputs and a piston model that answers the solenoids with extend
feedback after a physical actuation delay - the same way a PLC scan
would.  Pure simulation: no hardware exists.
"""

from __future__ import annotations

from pathlib import Path

from st_runtime import load_st

DT = 0.001                      # 1 ms PLC cycle
ST_PATH = Path(__file__).resolve().parent / "sorter.st"

# physical actuation delay of the pneumatic cylinder (s)
ACTUATION_DELAY = 0.010

SENSOR_NAMES = ("s1_raw", "s2_raw", "s3_raw", "s4_raw")
FEEDBACK_NAMES = ("extend_fb1", "extend_fb2", "extend_fb3")
SOLENOID_NAMES = ("gate1_sol", "gate2_sol", "gate3_sol")


class ConveyorSim:
    """One conveyor run: ST program + piston model + trace."""

    def __init__(self, src: str | None = None, pattern: int = 0):
        self.src = src if src is not None else ST_PATH.read_text()
        self.interp = load_st(self.src, dt=DT)
        self.t = 0.0
        self._fb_timers = [0.0, 0.0, 0.0]     # extend feedback countdowns
        self.trace = {name: [] for name in
                      ("t",) + SENSOR_NAMES + FEEDBACK_NAMES +
                      SOLENOID_NAMES +
                      ("conveyor_run", "jam_latched", "bin1_count",
                       "bin2_count", "bin3_count", "pass_count")}
        self.set_pattern(pattern)

    # ------------------------------------------------------------------
    def set_pattern(self, pattern: int):
        self.interp.set_variable("gate_pattern", int(pattern))

    def set(self, **inputs):
        for name, value in inputs.items():
            self.interp.set_variable(name, bool(value))

    def run(self, ms: int, **inputs):
        """Run `ms` 1 ms cycles with the given inputs held.

        The piston model computes the extend feedback from the
        solenoids; explicit inputs are applied after it, so a test can
        pin a feedback line (e.g. simulate a failed limit switch).
        """
        for _ in range(int(ms)):
            # piston model: feedback follows the solenoid with delay
            for i, (sol, fb) in enumerate(zip(SOLENOID_NAMES,
                                              FEEDBACK_NAMES)):
                if self.interp.get_variable(sol):
                    self._fb_timers[i] = max(self._fb_timers[i],
                                             ACTUATION_DELAY)
                self._fb_timers[i] = max(0.0, self._fb_timers[i] - DT)
                self.interp.set_variable(fb, self._fb_timers[i] > 0.0)
            self.set(**inputs)
            self.interp.run_cycle()
            self.t += DT
            for name in self.trace:
                if name == "t":
                    self.trace[name].append(self.t)
                else:
                    self.trace[name].append(self.interp.get_variable(name))

    # ------------------------------------------------------------------
    def get(self, name):
        return self.interp.get_variable(name)

    def fb_state(self, name):
        """Internal scope of a program-level FB instance (tests only)."""
        return self.interp.fb_instances[name]["__vars__"]

    def cycles(self) -> int:
        return len(self.trace["t"])
