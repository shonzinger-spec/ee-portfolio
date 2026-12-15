"""Nonlinear spatial-force harmonics and feed-forward q-axis cancellation demo."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MotorConfig:
    electrical_frequency_hz: float = 30.0
    sample_rate_hz: float = 6000.0
    duration_s: float = 0.5
    q_current_mean_a: float = 45.0
    q_current_ripple_a: float = 4.0
    q_current_ripple_hz: float = 2.0
    q_current_limit_a: float = 65.0
    torque_constant_nm_per_a: float = 0.08
    torque_saturation_nm_per_a3: float = 2e-6
    force_harmonic_6_n_per_a2: float = 0.0040
    force_harmonic_12_n_per_a2: float = 0.0018
    force_saturation_current_a: float = 90.0
    effective_force_radius_m: float = 0.08
    phase_6_rad: float = 0.35
    phase_12_rad: float = -0.70
    current_loop_tau_s: float = 0.00035
    torsional_inertia_kg_m2: float = 0.12
    mount_natural_hz: float = 280.0
    mount_damping_ratio: float = 0.08
    mount_radius_m: float = 0.22

    def validate(self) -> None:
        if min(self.electrical_frequency_hz, self.sample_rate_hz, self.duration_s,
               self.torque_constant_nm_per_a, self.force_saturation_current_a,
               self.torsional_inertia_kg_m2, self.mount_natural_hz,
               self.current_loop_tau_s) <= 0:
            raise ValueError("frequencies, gains, inertias, and time constants must be positive")
        if self.sample_rate_hz < 30 * self.electrical_frequency_hz:
            raise ValueError("sample rate must provide at least 30 samples per 12th-order cycle")
        if not 0 < self.mount_damping_ratio < 1:
            raise ValueError("mount damping ratio must be in (0, 1)")
        if self.q_current_limit_a <= self.q_current_mean_a:
            raise ValueError("current limit must exceed mean q-axis current")


def _spatial_force(iq: np.ndarray, theta: np.ndarray, cfg: MotorConfig) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Saturated quadratic stator-force model at electrical spatial orders 6 and 12."""
    sat = 1.0 + (iq / cfg.force_saturation_current_a) ** 2
    f6_amp = cfg.force_harmonic_6_n_per_a2 * iq**2 / sat
    f12_amp = cfg.force_harmonic_12_n_per_a2 * iq**2 / sat
    f6 = f6_amp * np.sin(6 * theta + cfg.phase_6_rad)
    f12 = f12_amp * np.sin(12 * theta + cfg.phase_12_rad)
    torque = (f6 + f12) * cfg.effective_force_radius_m
    return f6, f12, torque


def _mount_acceleration(torque_nm: np.ndarray, dt: float, cfg: MotorConfig) -> np.ndarray:
    """Integrate one-degree-of-freedom torsional mount and return base acceleration proxy."""
    inertia = cfg.torsional_inertia_kg_m2
    wn = 2 * np.pi * cfg.mount_natural_hz
    stiffness = inertia * wn**2
    damping = 2 * cfg.mount_damping_ratio * np.sqrt(stiffness * inertia)
    angle = 0.0; angular_velocity = 0.0
    accel = np.zeros_like(torque_nm)
    for k, torque in enumerate(torque_nm):
        angular_accel = (torque - damping * angular_velocity - stiffness * angle) / inertia
        angular_velocity += angular_accel * dt
        angle += angular_velocity * dt
        accel[k] = angular_accel * cfg.mount_radius_m
    return accel


def _spectrum_amplitude(signal: np.ndarray, sample_rate: float, frequency_hz: float) -> float:
    x = signal[len(signal) // 5:]
    x = x - np.mean(x)
    window = np.hanning(len(x))
    spectrum = np.fft.rfft(x * window)
    freqs = np.fft.rfftfreq(len(x), 1 / sample_rate)
    idx = int(np.argmin(abs(freqs - frequency_hz)))
    return float(2 * abs(spectrum[idx]) / max(np.sum(window), 1e-12))


def simulate(cfg: MotorConfig | None = None, feedforward: bool = True) -> dict:
    """Run a baseline or feed-forward harmonic-injection simulation."""
    c = cfg or MotorConfig()
    c.validate()
    n = int(round(c.duration_s * c.sample_rate_hz))
    dt = 1 / c.sample_rate_hz
    t = np.arange(n) * dt
    theta = 2 * np.pi * c.electrical_frequency_hz * t
    iq = c.q_current_mean_a + c.q_current_ripple_a * np.sin(2 * np.pi * c.q_current_ripple_hz * t)
    _, _, raw_ripple = _spatial_force(iq, theta, c)
    inj6_target = np.zeros(n); inj12_target = np.zeros(n)
    if feedforward:
        sat = 1.0 + (iq / c.force_saturation_current_a) ** 2
        f6_amp = c.force_harmonic_6_n_per_a2 * iq**2 / sat
        f12_amp = c.force_harmonic_12_n_per_a2 * iq**2 / sat
        torque6, torque12 = f6_amp * c.effective_force_radius_m, f12_amp * c.effective_force_radius_m
        kt_local = c.torque_constant_nm_per_a + 3 * c.torque_saturation_nm_per_a3 * iq**2
        alpha = min(1.0, dt / c.current_loop_tau_s)
        def inverse_loop_compensation(frequency_hz: float) -> tuple[float, float]:
            z = np.exp(-1j * 2 * np.pi * frequency_hz * dt)
            response = alpha / (1 - (1 - alpha) * z)
            return -float(np.angle(response)), 1 / float(abs(response))
        phase_advance6, amplitude_comp6 = inverse_loop_compensation(6 * c.electrical_frequency_hz)
        phase_advance12, amplitude_comp12 = inverse_loop_compensation(12 * c.electrical_frequency_hz)
        inj6_target = -torque6 / kt_local * amplitude_comp6 * np.sin(6 * theta + c.phase_6_rad + phase_advance6)
        inj12_target = -torque12 / kt_local * amplitude_comp12 * np.sin(12 * theta + c.phase_12_rad + phase_advance12)
    # The FOC current loop has first-order response. Phase advance compensates its known lag.
    inj6 = np.zeros(n); inj12 = np.zeros(n)
    for k in range(1, n):
        alpha = min(1.0, dt / c.current_loop_tau_s)
        inj6[k] = inj6[k - 1] + alpha * (inj6_target[k] - inj6[k - 1])
        inj12[k] = inj12[k - 1] + alpha * (inj12_target[k] - inj12[k - 1])
        total_inj = inj6[k] + inj12[k]
        if abs(iq[k] + total_inj) > c.q_current_limit_a:
            scale = max(0.0, (c.q_current_limit_a - iq[k]) / max(abs(total_inj), 1e-12))
            inj6[k] *= min(1.0, scale); inj12[k] *= min(1.0, scale)

    # Torque production includes a cubic saturation term; the FF uses local derivative.
    kt, k3 = c.torque_constant_nm_per_a, c.torque_saturation_nm_per_a3
    delta_current_torque = kt * (inj6 + inj12) + k3 * ((iq + inj6 + inj12)**3 - iq**3)
    residual = raw_ripple + delta_current_torque
    acceleration = _mount_acceleration(residual, dt, c)
    base_accel = _mount_acceleration(raw_ripple, dt, c) if feedforward else acceleration
    # Metrics exclude the startup transient; frequency amplitudes are evaluated at 6fe and 12fe.
    start = n // 5
    raw_rms = float(np.sqrt(np.mean(raw_ripple[start:]**2)))
    residual_rms = float(np.sqrt(np.mean(residual[start:]**2)))
    accel_rms = float(np.sqrt(np.mean(acceleration[start:]**2)))
    baseline_accel_rms = float(np.sqrt(np.mean(base_accel[start:]**2)))
    metrics = {
        "feedforward_enabled": bool(feedforward),
        "raw_torque_ripple_rms_nm": raw_rms,
        "residual_torque_ripple_rms_nm": residual_rms,
        "torque_ripple_reduction_pct": 100 * (1 - residual_rms / raw_rms) if raw_rms else 0.0,
        "baseline_mount_acceleration_rms_m_s2": baseline_accel_rms,
        "mount_acceleration_rms_m_s2": accel_rms,
        "vibration_proxy_reduction_pct": 100 * (1 - accel_rms / baseline_accel_rms) if baseline_accel_rms else 0.0,
        "torque_harmonic_6_nm": _spectrum_amplitude(residual, c.sample_rate_hz, 6 * c.electrical_frequency_hz),
        "torque_harmonic_12_nm": _spectrum_amplitude(residual, c.sample_rate_hz, 12 * c.electrical_frequency_hz),
        "peak_abs_injection_a": float(np.max(abs(inj6 + inj12))),
        "peak_total_q_current_a": float(np.max(abs(iq + inj6 + inj12))),
    }
    return {"time_s": t, "theta_e_rad": theta, "iq_base_a": iq,
            "injection_6_a": inj6, "injection_12_a": inj12,
            "raw_torque_ripple_nm": raw_ripple, "residual_torque_ripple_nm": residual,
            "mount_acceleration_m_s2": acceleration, "metrics": metrics, "config": c}


def compare(cfg: MotorConfig | None = None) -> dict:
    c = cfg or MotorConfig()
    baseline = simulate(c, feedforward=False)
    compensated = simulate(c, feedforward=True)
    baseline_metrics = baseline["metrics"]
    comp_metrics = compensated["metrics"]
    comp_metrics["baseline_mount_acceleration_rms_m_s2"] = baseline_metrics["mount_acceleration_rms_m_s2"]
    comp_metrics["vibration_proxy_reduction_pct"] = 100 * (1 - comp_metrics["mount_acceleration_rms_m_s2"] /
                                                              baseline_metrics["mount_acceleration_rms_m_s2"])
    return {"baseline": baseline, "compensated": compensated,
            "metrics": {"baseline": baseline_metrics, "compensated": comp_metrics}}
