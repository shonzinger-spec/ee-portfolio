"""Narrowband downlink MU-MIMO ZF/MMSE comparison with a fixed power budget."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Config:
    antennas: int = 64
    users: int = 8
    k_factor: float = 3.0
    total_power_w: float = 1.0
    seed: int = 212
    symbols: int = 30000
    user_angles_deg: tuple[float, ...] = (-52, -37, -22, -7, 8, 23, 38, 53)
    snr_db: tuple[float, ...] = (-5, 0, 5, 10, 15, 20, 25, 30)

    def validate(self) -> None:
        if self.antennas < self.users or self.users < 1:
            raise ValueError("require antennas >= users >= 1")
        if len(self.user_angles_deg) != self.users:
            raise ValueError("one azimuth is required per user")
        if self.k_factor < 0 or self.total_power_w <= 0 or self.symbols < 100:
            raise ValueError("K-factor must be nonnegative; power positive; symbols >= 100")
        if not self.snr_db or not all(math.isfinite(x) for x in self.snr_db):
            raise ValueError("snr_db must contain finite values")


def generate_channel(config: Config) -> np.ndarray:
    """Generate row-normalized Rician-like ULA channel (users x antennas).

    Each row is a deterministic steering vector plus independent diffuse complex
    Gaussian scatter. This is a deliberately compact synthetic channel, not a
    standards-based propagation model.
    """
    config.validate()
    rng = np.random.default_rng(config.seed)
    element = np.arange(config.antennas)
    angles = np.deg2rad(np.asarray(config.user_angles_deg, dtype=float))
    steering = np.exp(1j * np.pi * np.sin(angles[:, None]) * element[None, :])
    steering = steering / np.sqrt(config.antennas)
    scatter = (rng.standard_normal((config.users, config.antennas))
               + 1j * rng.standard_normal((config.users, config.antennas))) / np.sqrt(2 * config.antennas)
    los_scale = np.sqrt(config.k_factor / (config.k_factor + 1.0))
    nlos_scale = np.sqrt(1.0 / (config.k_factor + 1.0))
    channel = los_scale * steering + nlos_scale * scatter
    norms = np.linalg.norm(channel, axis=1, keepdims=True)
    if np.any(norms <= np.finfo(float).tiny):
        raise ValueError("degenerate channel row")
    return channel / norms


def precoder(channel: np.ndarray, method: str, noise_var: float,
             total_power_w: float = 1.0) -> np.ndarray:
    """Return normalized ZF or regularized-MMSE downlink precoder (M x K)."""
    h = np.asarray(channel, dtype=np.complex128)
    if h.ndim != 2 or h.shape[0] > h.shape[1]:
        raise ValueError("channel must be a users-by-antennas matrix with antennas >= users")
    if not np.isfinite(h).all() or noise_var <= 0 or total_power_w <= 0:
        raise ValueError("channel must be finite and noise/power positive")
    gram = h @ h.conj().T
    if method == "zf":
        regularizer = 0.0
    elif method == "mmse":
        regularizer = h.shape[0] * noise_var / total_power_w
    else:
        raise ValueError("method must be 'zf' or 'mmse'")
    raw = h.conj().T @ np.linalg.solve(gram + regularizer * np.eye(h.shape[0]),
                                      np.eye(h.shape[0]))
    norm = np.linalg.norm(raw, ord="fro")
    if not np.isfinite(norm) or norm <= np.finfo(float).tiny:
        raise ValueError("precoder is singular or non-finite")
    return raw * (np.sqrt(total_power_w) / norm)


def link_metrics(channel: np.ndarray, weights: np.ndarray, noise_var: float,
                 total_power_w: float, symbols: int, seed: int) -> dict:
    """Compute effective-channel and seeded Monte Carlo per-user link metrics."""
    h = np.asarray(channel, dtype=np.complex128)
    w = np.asarray(weights, dtype=np.complex128)
    users = h.shape[0]
    if not np.isfinite(noise_var) or noise_var <= 0 or total_power_w <= 0 or symbols < 1:
        raise ValueError("noise and total power must be positive; symbols must be positive")
    if w.shape != (h.shape[1], users):
        raise ValueError("precoder shape must be antennas-by-users")
    effective = h @ w
    desired_power = np.abs(np.diag(effective)) ** 2
    leakage = effective.copy()
    np.fill_diagonal(leakage, 0.0)
    interference_power = np.sum(np.abs(leakage) ** 2, axis=1)
    sinr = desired_power / (interference_power + noise_var)
    leakage_ratio = interference_power / np.maximum(desired_power, np.finfo(float).tiny)

    rng = np.random.default_rng(seed)
    stream = (rng.standard_normal((users, symbols)) + 1j * rng.standard_normal((users, symbols))) / np.sqrt(2.0)
    noise = np.sqrt(noise_var / 2.0) * (
        rng.standard_normal((users, symbols)) + 1j * rng.standard_normal((users, symbols)))
    desired = np.diag(effective)[:, None] * stream
    inter_stream = (effective - np.diag(np.diag(effective))) @ stream
    empirical = np.mean(np.abs(desired) ** 2, axis=1) / np.mean(np.abs(inter_stream + noise) ** 2, axis=1)
    return {
        "effective_channel": effective,
        "sinr_linear": sinr,
        "sinr_db": 10 * np.log10(np.maximum(sinr, np.finfo(float).tiny)),
        "empirical_sinr_linear": empirical,
        "leakage_ratio": leakage_ratio,
        "sum_rate_bps_hz": float(np.sum(np.log2(1 + sinr))),
        "tx_power_w": float(np.linalg.norm(w, ord="fro") ** 2),
        "noise_var": float(noise_var),
        "max_offdiag_abs": float(np.max(np.abs(leakage))),
    }


def run(config: Config) -> dict:
    config.validate()
    h = generate_channel(config)
    channel_condition = float(np.linalg.cond(h))
    rows = []
    for snr_db in config.snr_db:
        noise_var = config.total_power_w / (config.users * 10 ** (snr_db / 10.0))
        for method in ("zf", "mmse"):
            w = precoder(h, method, noise_var, config.total_power_w)
            metrics = link_metrics(h, w, noise_var, config.total_power_w,
                                   config.symbols, config.seed + int(round((snr_db + 100) * 10)))
            rows.append({"snr_db": float(snr_db), "method": method,
                         "noise_var": noise_var, "precoder": w, **metrics})
    return {"config": asdict(config), "channel": h,
            "channel_condition_number": channel_condition, "rows": rows}
