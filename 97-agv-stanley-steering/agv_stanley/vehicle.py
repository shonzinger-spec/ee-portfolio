"""Kinematic bicycle AGV with realistic actuator chains.

Model (rear-axle reference, no slip - a differential/steered AGV at
warehouse speeds):

    x_dot = v * cos(psi)
    y_dot = v * sin(psi)
    psi_dot = (v / L) * tan(delta)

Actuator chains between the controller's commands and the physics:

- drive: first-order lag on speed, dv/dt = (v_ref - v) / tau_drive, with
  v clamped to [0, v_max] (an AGV creeps forward; no reverse here);
- steering: the command is rate-limited (deg/s) and angle-limited, then
  passed through a first-order lag (the servo's own response time).

The pose is integrated with RK4 on (x, y, psi) with v and delta held over
the control step (ZOH, same convention as the drive's discrete update).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class VehicleConfig:
    wheelbase_m: float = 1.2               # L, rear axle to front axle
    v_max_m_s: float = 2.5
    tau_drive_s: float = 0.3               # speed loop lag
    steer_rate_max_rad_s: float = 2.1      # ~120 deg/s
    steer_angle_max_rad: float = 0.61      # ~35 deg
    tau_steer_s: float = 0.05              # steering servo lag
    dt_s: float = 1.0e-2                   # control period, 100 Hz

    def __post_init__(self):
        if self.wheelbase_m <= 0.0:
            raise ValueError("wheelbase_m must be positive")
        if self.v_max_m_s <= 0.0:
            raise ValueError("v_max_m_s must be positive")
        if self.tau_drive_s <= 0.0 or self.tau_steer_s <= 0.0:
            raise ValueError("time constants must be positive")
        if self.steer_rate_max_rad_s <= 0.0:
            raise ValueError("steer_rate_max_rad_s must be positive")
        if not 0.0 < self.steer_angle_max_rad < math.pi / 2:
            raise ValueError("steer_angle_max_rad must be in (0, 90 deg)")
        if self.dt_s <= 0.0:
            raise ValueError("dt_s must be positive")


class KinematicBicycle:
    """AGV state + actuator chain; step() advances one control period."""

    def __init__(self, cfg: VehicleConfig, x_m=0.0, y_m=0.0,
                 psi_rad=0.0, v_m_s=0.0):
        self.cfg = cfg
        self.x = float(x_m)
        self.y = float(y_m)
        self.psi = float(psi_rad)
        self.v = float(v_m_s)
        self.delta = 0.0                    # actual steer angle
        self._delta_target = 0.0            # after rate limit
        self._prev_cmd = 0.0

    # ------------------------------------------------------------------
    def front_axle(self):
        return (self.x + self.cfg.wheelbase_m * math.cos(self.psi),
                self.y + self.cfg.wheelbase_m * math.sin(self.psi))

    def step(self, delta_cmd_rad: float, v_ref_m_s: float):
        """One control step: actuators, then RK4 pose update. Returns
        (x, y, psi, v, delta, saturated_steer)."""
        cfg = self.cfg
        dt = cfg.dt_s

        # --- steering chain: rate limit, angle clamp, first-order lag ---
        d_cmd = max(-cfg.steer_rate_max_rad_s * dt,
                    min(cfg.steer_rate_max_rad_s * dt,
                        delta_cmd_rad - self._delta_target))
        self._delta_target += d_cmd
        self._delta_target = max(-cfg.steer_angle_max_rad,
                                 min(cfg.steer_angle_max_rad, self._delta_target))
        alpha = min(1.0, dt / cfg.tau_steer_s)
        self.delta += alpha * (self._delta_target - self.delta)
        saturated = abs(self._delta_target) >= cfg.steer_angle_max_rad - 1e-12

        # --- drive chain: first-order speed lag, forward only ---
        self.v += (v_ref_m_s - self.v) * min(1.0, dt / cfg.tau_drive_s)
        self.v = max(0.0, min(cfg.v_max_m_s, self.v))

        # --- pose: RK4 with (v, delta) held over the step ---
        def f(psi):
            return self.v * math.cos(psi), self.v * math.sin(psi), \
                (self.v / cfg.wheelbase_m) * math.tan(self.delta)

        k1 = f(self.psi)
        k2 = f(self.psi + 0.5 * dt * k1[2])
        k3 = f(self.psi + 0.5 * dt * k2[2])
        k4 = f(self.psi + dt * k3[2])
        self.x += dt * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]) / 6.0
        self.y += dt * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]) / 6.0
        self.psi += dt * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]) / 6.0
        self.psi = math.fmod(self.psi + math.pi, TWO_PI) - math.pi
        return self.x, self.y, self.psi, self.v, self.delta, saturated
