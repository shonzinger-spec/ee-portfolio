"""Digital maximum-power-point reference update rules."""
import numpy as np


def incremental_conductance_direction(voltage_v, current_a, delta_voltage_v,
                                      delta_current_a, slope_tolerance_a=1e-4):
    """Return +1/-1/0 from dP/dV = I + V*dI/dV around the MPP."""
    if voltage_v <= 0 or current_a < 0:
        raise ValueError("operating point must have positive voltage and nonnegative current")
    if abs(delta_voltage_v) <= 1e-9:
        if abs(delta_current_a) <= slope_tolerance_a:
            return 0
        return 1 if delta_current_a > 0 else -1
    incremental_conductance = delta_current_a / delta_voltage_v
    power_slope = current_a + voltage_v * incremental_conductance
    if power_slope > slope_tolerance_a:
        return 1
    if power_slope < -slope_tolerance_a:
        return -1
    return 0


def perturb_observe_direction(previous_power_w, current_power_w, direction,
                              power_tolerance_w=1e-6):
    if direction not in (-1, 1):
        raise ValueError("P&O direction must be -1 or +1")
    if current_power_w + power_tolerance_w < previous_power_w:
        return -direction
    return direction


class PeakScan:
    """Sweep the voltage down after a sudden power change, then return to the best point.

    P&O and incremental conductance only climb the slope they start on. Under partial shading
    the curve has several peaks, so a sweep is needed to find the highest.

    Power at voltage V cannot exceed V times the largest current the string can deliver, so the
    sweep stops once no lower voltage could beat the best point. The return is made in limited
    steps because one large jump upsets the converter and would trigger another sweep.
    """

    def __init__(self, low_v, high_v, max_current_a, step_v=3.0, return_step_v=5.0,
                 trigger_fraction=0.10, settle_samples=5):
        if not 0 < low_v < high_v or min(max_current_a, step_v, return_step_v) <= 0:
            raise ValueError("scan needs an increasing voltage range and positive current and steps")
        if not 0 < trigger_fraction < 1 or settle_samples < 1:
            raise ValueError("scan trigger must lie in (0, 1) with at least one settling sample")
        self.low_v, self.high_v, self.max_current_a = low_v, high_v, max_current_a
        self.step_v, self.return_step_v = step_v, return_step_v
        self.trigger_fraction, self.settle_samples = trigger_fraction, settle_samples
        self.phase = "track"
        self.target = high_v
        self.quiet = 0                # samples to wait before another trigger is allowed
        self.best_power, self.best_voltage = 0.0, high_v

    def update(self, voltage_v, power_w, previous_power_w):
        """Return the next reference while scanning, or None when the local tracker should run."""
        if self.phase == "track":
            if self.quiet:
                self.quiet -= 1
                return None
            if abs(power_w - previous_power_w) <= self.trigger_fraction * max(previous_power_w, 1e-9):
                return None
            self.phase, self.target = "sweep", self.high_v
            self.best_power, self.best_voltage = 0.0, voltage_v
            return self.target
        if self.phase == "sweep":
            if power_w > self.best_power:
                self.best_power, self.best_voltage = power_w, voltage_v
            following = self.target - self.step_v
            if following >= self.low_v and following * self.max_current_a > self.best_power:
                self.target = following
                return self.target
            self.phase = "return"
        self.target = min(self.target + self.return_step_v, self.best_voltage)
        if self.target >= self.best_voltage:
            self.phase, self.quiet = "track", self.settle_samples
        return self.target
