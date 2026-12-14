"""Digital velocity servo: PI law, anti-windup, saturation, feed-forward.

Per sample (period ts_s):

1. the quantized encoder angle is pushed into a delay line; the measured
   velocity is the finite difference of the quantized angle over
   `velocity_window_s` (a 20-bit absolute encoder differentiated over 2 ms
   has an LSB of 2*pi/2^20/2e-3 = 2.98e-3 rad/s - documented feedback noise,
   the drive has no observer in this study);
2. velocity error e = omega_ref - omega_meas;
3. PI integrator updated with conditional anti-windup: the integration is
   frozen while the torque output is saturated AND the error would push the
   command deeper into saturation, and the integral term itself is clamped
   to +/-integral_limit_nm;
4. feed-forward torque T_ff(theta_enc) from the compensation map is added
   (or not, when disabled);
5. the command is saturated to the symmetric torque ceiling and applied to
   the plant as a zero-order-held input for one sample.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .plant import MechanicalPlant, PlantConfig, TWO_PI
from .feedforward import CompensationMap, interpolate_scalar


@dataclass(frozen=True)
class DriveConfig:
    ts_s: float = 1.0e-4                   # control period, 10 kHz
    kp_nm_s_per_rad: float = 0.36          # Kp, N*m per rad/s
    ki_nm_per_rad: float = 13.5            # Ki, N*m per rad
    integral_limit_nm: float = 0.6         # clamp on the integral term
    velocity_window_s: float = 2.0e-3      # encoder differentiation window

    def __post_init__(self):
        if self.ts_s <= 0.0:
            raise ValueError("ts_s must be positive")
        if self.kp_nm_s_per_rad <= 0.0 or self.ki_nm_per_rad <= 0.0:
            raise ValueError("PI gains must be positive")
        if self.integral_limit_nm <= 0.0:
            raise ValueError("integral_limit_nm must be positive")
        if self.velocity_window_s < self.ts_s:
            raise ValueError("velocity_window_s must be >= ts_s")


# Module-level switch so the negative gate can disable the conditional
# integration freeze (mutant M7) without touching the PI gains.
ANTI_WINDUP = True


class VelocityServo:
    """Closed-loop servo around a MechanicalPlant with an optional map."""

    def __init__(self, plant_cfg: PlantConfig, drive_cfg: DriveConfig,
                 map_: CompensationMap | None = None, feedforward: bool = False):
        self.plant_cfg = plant_cfg
        self.cfg = drive_cfg
        self.map = map_
        self.feedforward = bool(feedforward) and map_ is not None
        if self.feedforward:
            self.map.validate(plant_cfg)
        n_window = max(1, int(round(drive_cfg.velocity_window_s / drive_cfg.ts_s)))
        self._theta_hist = [0.0] * n_window
        self.integral_nm = 0.0
        self.plant = MechanicalPlant(plant_cfg)

    # ------------------------------------------------------------------
    def _measured_velocity(self):
        """Quantized-angle finite difference over the window (rad/s)."""
        counts = round(self.plant.theta * self.plant_cfg.encoder_counts_per_rev / TWO_PI)
        theta_enc = counts * self.plant_cfg.encoder_rad_per_count
        oldest = self._theta_hist[0]
        self._theta_hist.append(theta_enc)
        self._theta_hist.pop(0)
        # unwrap the small window difference (encoder can cross 0/2*pi)
        d = theta_enc - oldest
        if d > math.pi:
            d -= TWO_PI
        elif d < -math.pi:
            d += TWO_PI
        return d / (self.cfg.velocity_window_s), theta_enc

    def step(self, omega_ref_rad_s):
        """One control step.

        Returns (theta_true, omega_true, torque_cmd_nm, torque_ff_nm,
        omega_meas_rad_s, theta_enc_rad, saturated) - a plain tuple; this
        is the hot loop of the calibration drags (~4M steps per run).
        """
        omega_meas, theta_enc = self._measured_velocity()
        err = omega_ref_rad_s - omega_meas

        t_ff = interpolate_scalar(self.map, theta_enc) if self.feedforward else 0.0
        unsat = self.cfg.kp_nm_s_per_rad * err + self.integral_nm + t_ff

        lim = self.plant_cfg.torque_limit_nm
        t_cmd = lim if unsat > lim else (-lim if unsat < -lim else unsat)
        saturated = unsat > lim or unsat < -lim
        if not (ANTI_WINDUP and saturated
                and err * (1.0 if unsat >= 0.0 else -1.0) > 0.0):
            self.integral_nm += self.cfg.ki_nm_per_rad * err * self.cfg.ts_s
            ilim = self.cfg.integral_limit_nm
            if self.integral_nm > ilim:
                self.integral_nm = ilim
            elif self.integral_nm < -ilim:
                self.integral_nm = -ilim

        theta, omega = self.plant.step(t_cmd, self.cfg.ts_s)
        return theta, omega, t_cmd, t_ff, omega_meas, theta_enc, saturated

    def run(self, omega_ref_series):
        """Run a reference series; returns dict of recorded arrays.

        ``torque_pi_nm`` is the velocity-loop's own output (total command
        minus feed-forward): the burden the loop carries.  The TOTAL
        command always contains the physical cogging - feed-forward moves
        that burden out of the loop, it does not delete the torque.
        """
        n = len(omega_ref_series)
        out = {
            "theta_rad": np.empty(n),
            "omega_rad_s": np.empty(n),
            "torque_cmd_nm": np.empty(n),
            "torque_ff_nm": np.empty(n),
            "torque_pi_nm": np.empty(n),
            "omega_meas_rad_s": np.empty(n),
            "saturated": np.zeros(n, dtype=bool),
        }
        th_o = out["theta_rad"]
        w_o = out["omega_rad_s"]
        tc_o = out["torque_cmd_nm"]
        tf_o = out["torque_ff_nm"]
        tp_o = out["torque_pi_nm"]
        wm_o = out["omega_meas_rad_s"]
        sat_o = out["saturated"]
        step = self.step
        for i, ref in enumerate(omega_ref_series):
            (th_o[i], w_o[i], tc_o[i], tf_o[i], wm_o[i],
             _tenc, sat_o[i]) = step(float(ref))
            tp_o[i] = tc_o[i] - tf_o[i]
        return out
