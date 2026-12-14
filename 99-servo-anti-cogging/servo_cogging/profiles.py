"""Reference motion profiles: steady sweep and trapezoidal move."""

from __future__ import annotations

import numpy as np


def steady_sweep(omega_rad_s: float, duration_s: float, ts_s: float):
    """Constant-velocity reference; the workhorse of ripple measurements."""
    n = int(round(duration_s / ts_s))
    return np.full(n, float(omega_rad_s))


def trapezoid_velocity(t_s, v_max_rad_s, accel_rad_s2, decel_rad_s2=None,
                       hold_s=0.0):
    """Trapezoidal velocity profile and its exact analytic position.

    t_s: sample times (s, strictly increasing). The profile accelerates at
    accel_rad_s2 to v_max, cruises while the ramp time budget lasts, then
    decelerates back to zero, then holds for hold_s. Here the move is
    defined by the time array given (the caller picks a duration long
    enough to contain accel + cruise + decel); cruise time is whatever
    remains after the ramps, floored at 0.

    Returns (omega_ref, theta_ref) with theta_ref the exact integral of
    omega_ref (analytic, not a numeric cumsum, so the tracking-error check
    does not measure its own integration method).
    """
    t_s = np.asarray(t_s, dtype=float)
    decel = accel_rad_s2 if decel_rad_s2 is None else decel_rad_s2
    t_acc = v_max_rad_s / accel_rad_s2
    t_dec = v_max_rad_s / decel
    t_total = float(t_s[-1]) - float(hold_s)
    t_cruise = max(0.0, t_total - t_acc - t_dec)
    t_dec_start = t_acc + t_cruise

    omega = np.empty_like(t_s)
    theta = np.empty_like(t_s)

    # segment 1: acceleration 0..t_acc (parabola then linear)
    m1 = t_s <= t_acc
    omega[m1] = accel_rad_s2 * t_s[m1]
    theta[m1] = 0.5 * accel_rad_s2 * t_s[m1] ** 2

    # segment 2: cruise
    m2 = (t_s > t_acc) & (t_s <= t_dec_start)
    theta_acc = 0.5 * v_max_rad_s * t_acc
    omega[m2] = v_max_rad_s
    theta[m2] = theta_acc + v_max_rad_s * (t_s[m2] - t_acc)

    # segment 3: deceleration
    m3 = (t_s > t_dec_start) & (t_s <= t_total)
    theta_pre = theta_acc + v_max_rad_s * t_cruise
    tau = t_s[m3] - t_dec_start
    omega[m3] = v_max_rad_s - decel * tau
    theta[m3] = theta_pre + v_max_rad_s * tau - 0.5 * decel * tau ** 2

    # segment 4: hold at rest
    m4 = t_s > t_total
    theta_stop = theta_pre + 0.5 * v_max_rad_s * t_dec
    omega[m4] = 0.0
    theta[m4] = theta_stop

    return omega, theta
