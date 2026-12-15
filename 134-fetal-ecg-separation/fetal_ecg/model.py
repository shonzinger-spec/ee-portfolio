"""Generated ECG mixtures, symmetric FastICA, NLMS refinement and QRS metrics."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    sample_rate_hz: float
    duration_s: float
    maternal_rate_bpm: float
    fetal_rate_bpm: float
    abdominal_channels: int
    maternal_amplitudes: tuple[float, ...]
    fetal_amplitudes: tuple[float, ...]
    noise_sd: float
    baseline_wander_amplitude: float
    maternal_reference_noise_sd: float
    lms_taps: int
    lms_mu: float
    rng_seed: int

    def __post_init__(self) -> None:
        numeric = [self.sample_rate_hz, self.duration_s, self.maternal_rate_bpm,
                   self.fetal_rate_bpm, self.noise_sd, self.baseline_wander_amplitude,
                   self.maternal_reference_noise_sd, self.lms_mu, *self.maternal_amplitudes,
                   *self.fetal_amplitudes]
        if not np.isfinite(numeric).all():
            raise ValueError("configuration values must be finite")
        if min(self.sample_rate_hz, self.duration_s, self.maternal_rate_bpm,
               self.fetal_rate_bpm, self.abdominal_channels, self.lms_taps) <= 0:
            raise ValueError("sampling, duration, rates, channel count, and LMS taps must be positive")
        if self.abdominal_channels < 2 or self.lms_taps > self.sample_rate_hz:
            raise ValueError("ICA needs at least two channels and a finite LMS memory")
        if len(self.maternal_amplitudes) != self.abdominal_channels or len(self.fetal_amplitudes) != self.abdominal_channels:
            raise ValueError("each abdominal channel needs maternal and fetal mixing gains")
        if min(self.noise_sd, self.baseline_wander_amplitude, self.maternal_reference_noise_sd) < 0:
            raise ValueError("noise levels must be nonnegative")
        if not 0 < self.lms_mu < 1:
            raise ValueError("normalized LMS step size must be in (0, 1)")


@dataclass(frozen=True)
class Scenario:
    name: str
    config: Config


def _ecg_source(t: np.ndarray, rate_bpm: float, jitter: float,
                rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Make synthetic ECG-like beats from Gaussian P/QRS/T components."""
    period = 60.0 / rate_bpm
    event_times = []
    beat = 0
    while beat * period < t[-1] + period:
        event_times.append(0.25 + beat * period + rng.normal(0.0, jitter))
        beat += 1
    signal = np.zeros_like(t)
    for r_time in event_times:
        # amplitudes and widths are stylized signal-generation parameters only
        signal += 0.12 * np.exp(-0.5 * ((t - (r_time - .19)) / .035) ** 2)
        signal -= 0.16 * np.exp(-0.5 * ((t - (r_time - .018)) / .010) ** 2)
        signal += 1.00 * np.exp(-0.5 * ((t - r_time) / .012) ** 2)
        signal -= 0.24 * np.exp(-0.5 * ((t - (r_time + .025)) / .014) ** 2)
        signal += 0.28 * np.exp(-0.5 * ((t - (r_time + .22)) / .055) ** 2)
    return signal, np.asarray([r for r in event_times if 0 <= r < t[-1]])


def generate_signals(cfg: Config) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(cfg.rng_seed)
    n = int(round(cfg.sample_rate_hz * cfg.duration_s))
    t = np.arange(n) / cfg.sample_rate_hz
    maternal, maternal_r = _ecg_source(t, cfg.maternal_rate_bpm, .004, rng)
    fetal, fetal_r = _ecg_source(t, cfg.fetal_rate_bpm, .002, rng)
    mix = np.empty((n, cfg.abdominal_channels))
    for channel, (m_gain, f_gain) in enumerate(zip(cfg.maternal_amplitudes, cfg.fetal_amplitudes)):
        wander = cfg.baseline_wander_amplitude * np.sin(2*np.pi*(.18 + .03*channel)*t + channel*.4)
        mix[:, channel] = (m_gain * maternal + f_gain * fetal + wander
                           + rng.normal(0, cfg.noise_sd, n))
    maternal_reference = maternal + rng.normal(0, cfg.maternal_reference_noise_sd, n)
    return {"time_s": t, "maternal_truth": maternal, "fetal_truth": fetal,
            "maternal_r_times_s": maternal_r, "fetal_r_times_s": fetal_r,
            "abdominal_mix": mix, "maternal_reference": maternal_reference}


def _symmetric_decorrelation(weights: np.ndarray) -> np.ndarray:
    eigvals, eigvecs = np.linalg.eigh(weights @ weights.T)
    if np.min(eigvals) <= 1e-12:
        raise ValueError("ICA decorrelation matrix is singular")
    return (eigvecs * (1.0 / np.sqrt(eigvals))) @ eigvecs.T @ weights


def fastica(mixture: np.ndarray, *, seed: int = 0, max_iter: int = 500,
            tolerance: float = 1e-7) -> tuple[np.ndarray, dict[str, Any]]:
    """Symmetric tanh FastICA on a channels-by-sources reduced whitened space."""
    x = np.asarray(mixture, dtype=float)
    if x.ndim != 2 or x.shape[0] < 2 or x.shape[1] < 2 or not np.isfinite(x).all():
        raise ValueError("ICA input must be a finite samples-by-channels matrix")
    centered = x - x.mean(axis=0)
    cov = centered.T @ centered / len(centered)
    eigvals, eigvecs = np.linalg.eigh(cov)
    order = np.argsort(eigvals)[::-1]
    eigvals, eigvecs = eigvals[order], eigvecs[:, order]
    if eigvals[1] <= max(eigvals[0], 1.0) * 1e-12:
        raise ValueError("ICA mixture is rank deficient")
    components = 2
    whitener = eigvecs[:, :components] / np.sqrt(eigvals[:components])
    z = centered @ whitener
    rng = np.random.default_rng(seed)
    w = _symmetric_decorrelation(rng.normal(size=(components, components)))
    converged = False
    for iteration in range(1, max_iter + 1):
        projected = z @ w.T
        g = np.tanh(projected)
        gp = 1.0 - g*g
        w_next = g.T @ z / len(z) - np.diag(gp.mean(axis=0)) @ w
        w_next = _symmetric_decorrelation(w_next)
        convergence = float(np.max(np.abs(np.abs(np.diag(w_next @ w.T)) - 1.0)))
        w = w_next
        if convergence < tolerance:
            converged = True
            break
    sources = z @ w.T
    return sources, {"converged": converged, "iterations": iteration,
                     "convergence_delta": convergence, "explained_variance": eigvals[:components].tolist()}


def nlms_cancel(desired: np.ndarray, reference: np.ndarray, taps: int,
                mu: float) -> tuple[np.ndarray, np.ndarray]:
    """Streaming normalized LMS estimate of reference-correlated interference."""
    d = np.asarray(desired, dtype=float)
    x = np.asarray(reference, dtype=float)
    if d.ndim != 1 or x.ndim != 1 or d.shape != x.shape or not np.isfinite(d).all() or not np.isfinite(x).all():
        raise ValueError("NLMS signals must be equal-length finite vectors")
    if taps < 1 or not 0 < mu < 1:
        raise ValueError("NLMS requires positive taps and a step size in (0, 1)")
    weights = np.zeros(taps)
    estimate = np.zeros_like(d)
    residual = np.zeros_like(d)
    history = np.zeros(taps)
    for i in range(len(d)):
        history[1:] = history[:-1]
        history[0] = x[i]
        estimate[i] = weights @ history
        residual[i] = d[i] - estimate[i]
        weights += (mu * residual[i] * history) / (1e-8 + history @ history)
    return residual, estimate


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    if np.std(a) == 0 or np.std(b) == 0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def detect_qrs(signal: np.ndarray, sample_rate_hz: float, *, refractory_s: float = .30) -> np.ndarray:
    """Offline peak finder using robust amplitude threshold and refractory interval."""
    x = np.abs(np.asarray(signal, dtype=float))
    if x.ndim != 1 or len(x) < 3 or not np.isfinite(x).all():
        raise ValueError("QRS detector expects a finite one-dimensional signal")
    med = float(np.median(x))
    mad = float(np.median(np.abs(x - med)))
    threshold = med + max(3.0 * 1.4826 * mad, 0.08 * float(np.max(x)))
    candidates = np.flatnonzero((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:]) & (x[1:-1] > threshold)) + 1
    refractory = max(1, int(round(sample_rate_hz * refractory_s)))
    chosen: list[int] = []
    for index in candidates:
        if not chosen or index - chosen[-1] >= refractory:
            chosen.append(int(index))
        elif x[index] > x[chosen[-1]]:
            chosen[-1] = int(index)
    return np.asarray(chosen, dtype=int)


def score_qrs(detected_s: np.ndarray, truth_s: np.ndarray, tolerance_s: float = .05) -> dict[str, float | int]:
    used: set[int] = set()
    tp = 0
    for detected in detected_s:
        candidates = [(abs(float(detected) - float(truth)), j) for j, truth in enumerate(truth_s)
                      if j not in used and abs(float(detected) - float(truth)) <= tolerance_s]
        if candidates:
            _, j = min(candidates)
            used.add(j)
            tp += 1
    fp, fn = len(detected_s) - tp, len(truth_s) - tp
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {"true_positive": tp, "false_positive": fp, "false_negative": fn,
            "precision": precision, "recall": recall,
            "f1": 2*precision*recall/(precision+recall) if precision+recall else 0.0}


def run_pipeline(scenario: Scenario) -> dict[str, Any]:
    cfg = scenario.config
    signals = generate_signals(cfg)
    abdominal = signals["abdominal_mix"]
    ica_sources, ica_info = fastica(abdominal, seed=cfg.rng_seed)
    ref = signals["maternal_reference"]
    ref_corr = [_corr(ica_sources[:, k], ref) for k in range(ica_sources.shape[1])]
    maternal_index = int(np.argmax(np.abs(ref_corr)))
    fetal_index = 1 - maternal_index
    maternal_component = ica_sources[:, maternal_index]
    fetal_component = ica_sources[:, fetal_index]
    fetal_refined, lms_estimate = nlms_cancel(fetal_component, ref,
                                              cfg.lms_taps, cfg.lms_mu)
    # ICA sign is arbitrary; orient toward positive-skew R-wave morphology without truth labels.
    fetal_truth = signals["fetal_truth"]
    centered = fetal_refined - np.mean(fetal_refined)
    skew = np.mean(centered**3) / max(np.std(fetal_refined)**3, 1e-12)
    if skew < 0:
        fetal_refined = -fetal_refined
        fetal_component = -fetal_component
        lms_estimate = -lms_estimate
    single_mix = abdominal[:, 0]
    raw_reference_scaled = single_mix / max(np.std(single_mix), 1e-12)
    clean_scaled = fetal_refined / max(np.std(fetal_refined), 1e-12)
    raw_peaks = signals["time_s"][detect_qrs(raw_reference_scaled, cfg.sample_rate_hz)]
    clean_peaks = signals["time_s"][detect_qrs(clean_scaled, cfg.sample_rate_hz)]
    qrs = score_qrs(clean_peaks, signals["fetal_r_times_s"])
    raw_qrs = score_qrs(raw_peaks, signals["fetal_r_times_s"])
    fetal_corr = _corr(fetal_refined, fetal_truth)
    maternal_corr_before = abs(_corr(fetal_component, ref))
    maternal_corr_after = abs(_corr(fetal_refined, ref))
    return {
        "scenario": scenario.name,
        "sample_rate_hz": cfg.sample_rate_hz,
        "duration_s": cfg.duration_s,
        "abdominal_channel_count": cfg.abdominal_channels,
        "ica_converged": ica_info["converged"],
        "ica_iterations": ica_info["iterations"],
        "ica_convergence_delta": ica_info["convergence_delta"],
        "maternal_component_index": maternal_index,
        "maternal_reference_component_correlations": ref_corr,
        "fetal_source_truth_correlation": fetal_corr,
        "maternal_reference_correlation_before_lms": maternal_corr_before,
        "maternal_reference_correlation_after_lms": maternal_corr_after,
        "raw_lead_qrs_metrics": raw_qrs,
        "separated_qrs_metrics": qrs,
        "fetal_beats_truth_count": len(signals["fetal_r_times_s"]),
        "time_s": signals["time_s"],
        "maternal_truth": signals["maternal_truth"],
        "fetal_truth": fetal_truth,
        "maternal_reference": ref,
        "abdominal_mix": abdominal,
        "maternal_ica_component": maternal_component,
        "fetal_ica_component": fetal_component,
        "lms_maternal_estimate": lms_estimate,
        "fetal_clean": fetal_refined,
        "fetal_truth_r_times_s": signals["fetal_r_times_s"],
        "maternal_truth_r_times_s": signals["maternal_r_times_s"],
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    data["config"]["maternal_amplitudes"] = tuple(data["config"]["maternal_amplitudes"])
    data["config"]["fetal_amplitudes"] = tuple(data["config"]["fetal_amplitudes"])
    return Scenario(str(data["name"]), Config(**data["config"]))
