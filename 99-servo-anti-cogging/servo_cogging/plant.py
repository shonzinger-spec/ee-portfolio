"""Mechanical plant: cogging torque, friction, inertia, quantizing encoder.

Model
-----
One mechanical degree of freedom (shaft angle theta, rad) driven by an ideal
torque source (the current loop is assumed far faster than every time scale
studied here, so commanded torque == electromagnetic torque, zero-lag):

    J * dtheta2/dt2 = T_motor + T_cog(theta) - b*omega - T_c*tanh(omega/w_l)

with

    T_cog(theta) = sum_k A_k * sin(k*m*theta + phi_k)          (N*m)

where m = lcm(slots, poles) is the number of cogging periods per mechanical
revolution (the classic slot/pole "cogging LCM" count for a PMSM) and the
harmonics k = 1..K decay with the same per-slot reluctance geometry.

T_cog is a conservative position force: T_cog = -dU/dtheta with

    U(theta) = sum_k (A_k / (k*m)) * cos(k*m*theta + phi_k)    (N*m*rad)

so the mechanical energy balance of a free spin-down is exactly

    d/dt (J*omega^2/2 + U) = -b*omega^2 - T_c*tanh(omega/w_l)*omega  <= 0

which test P03 in main.py verifies numerically.

Friction is viscous b*omega plus a Coulomb term smoothed by tanh(omega/w_l)
so the right-hand side stays differentiable through omega = 0 (an abrupt
sign(omega) makes RK4 chatter); at any practical speed |omega| >> w_l the
tanh is exactly +/-1 and the term is the true Coulomb pair +/-T_c.

The absolute encoder quantizes theta to `encoder_counts_per_rev` counts; the
drive only ever sees the quantized angle, which is what makes the calibration
map indexing honest (real maps are indexed in encoder counts, not float radians).

Integration is classical RK4 on the state (theta, omega) with the applied
torque T_motor held zero-order-held over the control step (the drive updates
the torque once per sample); the state-dependent cogging and friction terms
are re-evaluated at every RK4 substage.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class PlantConfig:
    """Physical constants of the simulated servo axis."""

    inertia_kg_m2: float = 2.4e-3          # J, load + rotor reflected
    viscous_nms_per_rad: float = 9.0e-4    # b, viscous friction coefficient
    coulomb_nm: float = 6.0e-3             # T_c, Coulomb friction magnitude
    stribeck_omega_rad_s: float = 0.05     # w_l, tanh smoothing width
    torque_limit_nm: float = 1.2           # drive torque ceiling (symmetric)

    slots: int = 12                        # stator slot count
    poles: int = 10                        # rotor pole count
    harmonic_amplitudes_nm: tuple = (22.0e-3, 9.5e-3, 4.2e-3)  # A_k, N*m
    harmonic_phases_rad: tuple = (0.0, 1.1, 2.3)               # phi_k, rad

    encoder_counts_per_rev: int = 1 << 20  # 20-bit absolute encoder

    @property
    def cogging_periods_per_rev(self) -> int:
        """m = lcm(slots, poles): cogging periods per mechanical revolution."""
        return math.lcm(self.slots, self.poles)

    @property
    def harmonic_orders(self) -> tuple:
        """Per-rev orders of the modelled cogging harmonics (m, 2m, 3m)."""
        m = self.cogging_periods_per_rev
        return tuple(m * (k + 1) for k in range(len(self.harmonic_amplitudes_nm)))

    @property
    def encoder_rad_per_count(self) -> float:
        return TWO_PI / self.encoder_counts_per_rev

    @property
    def cogging_rms_nm(self) -> float:
        """RMS of T_cog over a revolution: sqrt(sum A_k^2 / 2) for sines."""
        a = np.asarray(self.harmonic_amplitudes_nm, dtype=float)
        return float(np.sqrt(np.sum(a * a) / 2.0))

    def __post_init__(self):
        if self.inertia_kg_m2 <= 0.0:
            raise ValueError("inertia_kg_m2 must be positive")
        if self.viscous_nms_per_rad < 0.0:
            raise ValueError("viscous_nms_per_rad must be non-negative")
        if self.coulomb_nm < 0.0:
            raise ValueError("coulomb_nm must be non-negative")
        if self.stribeck_omega_rad_s <= 0.0:
            raise ValueError("stribeck_omega_rad_s must be positive")
        if self.torque_limit_nm <= 0.0:
            raise ValueError("torque_limit_nm must be positive")
        if self.slots <= 0 or self.poles <= 0:
            raise ValueError("slots and poles must be positive")
        if self.encoder_counts_per_rev < 256:
            raise ValueError("encoder_counts_per_rev implausibly small")
        n = len(self.harmonic_amplitudes_nm)
        if n == 0 or len(self.harmonic_phases_rad) != n:
            raise ValueError("harmonic amplitude/phase tables must match")
        if any(a <= 0.0 for a in self.harmonic_amplitudes_nm):
            raise ValueError("harmonic amplitudes must be positive")


def _orders_rad(cfg: PlantConfig) -> np.ndarray:
    """Angular frequencies of the cogging harmonics (rad per rad of theta)."""
    m = cfg.cogging_periods_per_rev
    ks = np.arange(1, len(cfg.harmonic_amplitudes_nm) + 1, dtype=float)
    return ks * float(m)


def cogging_torque(cfg: PlantConfig, theta):
    """T_cog(theta) in N*m; theta in rad, any shape, periodic with 2*pi."""
    theta = np.asarray(theta, dtype=float)
    orders = _orders_rad(cfg)
    amps = np.asarray(cfg.harmonic_amplitudes_nm, dtype=float)
    phases = np.asarray(cfg.harmonic_phases_rad, dtype=float)
    arg = orders[:, None] * theta[None, :] + phases[:, None]
    return (amps[:, None] * np.sin(arg)).sum(axis=0).reshape(theta.shape)


def cogging_potential(cfg: PlantConfig, theta):
    """U(theta) in N*m*rad with T_cog = -dU/dtheta; additive constant chosen
    so U(0) = sum_k A_k*cos(phi_k)/(k*m)."""
    theta = np.asarray(theta, dtype=float)
    orders = _orders_rad(cfg)
    amps = np.asarray(cfg.harmonic_amplitudes_nm, dtype=float)
    phases = np.asarray(cfg.harmonic_phases_rad, dtype=float)
    arg = orders[:, None] * theta[None, :] + phases[:, None]
    return (amps[:, None] / orders[:, None] * np.cos(arg)).sum(axis=0).reshape(theta.shape)


def cogging_potential_grad_check(cfg: PlantConfig, theta, eps=1e-6):
    """Central-difference -dU/dtheta vs T_cog(theta); returns worst abs error."""
    theta = np.asarray(theta, dtype=float)
    num = -(cogging_potential(cfg, theta + eps) - cogging_potential(cfg, theta - eps)) / (2 * eps)
    return float(np.max(np.abs(num - cogging_torque(cfg, theta))))


def friction_torque(cfg: PlantConfig, omega):
    """b*omega + T_c*tanh(omega/w_l) in N*m (always opposes the motion)."""
    omega = np.asarray(omega, dtype=float)
    return cfg.viscous_nms_per_rad * omega + cfg.coulomb_nm * np.tanh(
        omega / cfg.stribeck_omega_rad_s
    )


def dissipated_power(cfg: PlantConfig, omega):
    """Mechanical power burned by friction, W: b*w^2 + T_c*tanh(w/w_l)*w >= 0."""
    omega = np.asarray(omega, dtype=float)
    return cfg.viscous_nms_per_rad * omega * omega + cfg.coulomb_nm * np.tanh(
        omega / cfg.stribeck_omega_rad_s
    ) * omega


def encode_angle(cfg: PlantConfig, theta):
    """Quantize theta to the absolute encoder grid (rad, wrapped to [0, 2*pi))."""
    counts = np.round(np.asarray(theta, dtype=float) * cfg.encoder_counts_per_rev / TWO_PI)
    theta_q = counts * cfg.encoder_rad_per_count
    return np.mod(theta_q, TWO_PI)


def _scalar_tables(cfg: PlantConfig):
    """(orders, amplitudes, phases) as plain float tuples for the hot loop."""
    m = cfg.cogging_periods_per_rev
    orders = tuple(float(m * (k + 1)) for k in range(len(cfg.harmonic_amplitudes_nm)))
    return orders, tuple(cfg.harmonic_amplitudes_nm), tuple(cfg.harmonic_phases_rad)


def cogging_scalar(orders, amps, phases, theta: float) -> float:
    t = 0.0
    for o, a, p in zip(orders, amps, phases):
        t += a * math.sin(o * theta + p)
    return t


def friction_scalar(b, tc, w_l, omega: float) -> float:
    return b * omega + tc * math.tanh(omega / w_l)


class MechanicalPlant:
    """RK4-integrated single-axis mechanical state with a ZOH torque input."""

    def __init__(self, cfg: PlantConfig, theta0_rad=0.0, omega0_rad_s=0.0):
        self.cfg = cfg
        self._tables = _scalar_tables(cfg)
        self.theta = float(theta0_rad)
        self.omega = float(omega0_rad_s)

    # -- right-hand side ----------------------------------------------------
    def _rhs(self, theta, omega, torque_nm):
        """d(theta)/dt = omega; d(omega)/dt = net torque / J."""
        orders, amps, phases = self._tables
        t_net = (
            torque_nm
            + cogging_scalar(orders, amps, phases, theta)
            - friction_scalar(
                self.cfg.viscous_nms_per_rad,
                self.cfg.coulomb_nm,
                self.cfg.stribeck_omega_rad_s,
                omega,
            )
        )
        return omega, t_net / self.cfg.inertia_kg_m2

    def step(self, torque_nm, dt_s):
        """Advance one control step of length dt_s with torque held constant.

        Classical RK4 with the zero-order-held input; cogging and friction
        (the state-dependent terms) are evaluated inside every substage.
        Returns (theta, omega) at the end of the step.
        """
        t = torque_nm
        y = (self.theta, self.omega)

        k1 = self._rhs(y[0], y[1], t)
        k2 = self._rhs(y[0] + 0.5 * dt_s * k1[0], y[1] + 0.5 * dt_s * k1[1], t)
        k3 = self._rhs(y[0] + 0.5 * dt_s * k2[0], y[1] + 0.5 * dt_s * k2[1], t)
        k4 = self._rhs(y[0] + dt_s * k3[0], y[1] + dt_s * k3[1], t)

        self.theta = np.mod(
            self.theta + dt_s * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]) / 6.0, TWO_PI
        )
        self.omega = self.omega + dt_s * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]) / 6.0
        return self.theta, self.omega

    # -- helpers used by the checks -----------------------------------------
    def kinetic_energy_j(self):
        return 0.5 * self.cfg.inertia_kg_m2 * self.omega * self.omega

    def potential_energy_j(self):
        return float(cogging_potential(self.cfg, np.array([self.theta]))[0])
