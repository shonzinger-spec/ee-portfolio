"""Digital maximum-power-point reference update rules."""


def perturb_observe(previous_voltage_v, previous_power_w, direction,
                    voltage_step_v=0.8, power_tolerance_w=1e-6):
    if direction not in (-1, 1):
        raise ValueError("P&O direction must be -1 or +1")
    return direction if previous_power_w >= -power_tolerance_w else -direction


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
