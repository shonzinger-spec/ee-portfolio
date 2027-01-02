"""Block-Hankel N4SID-style subspace identification for discrete MIMO data."""

from __future__ import annotations

from dataclasses import dataclass
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np


EXCITATION_MIN = 1e-3  # weakest input pattern as a share of the strongest


@dataclass(frozen=True)
class Config:
    order: int = 2
    block_rows: int = 12
    sample_time_s: float = 0.01

    def __post_init__(self) -> None:
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (self.order, self.block_rows)):
            raise ValueError("order and block rows must be whole numbers")
        if self.order < 1 or self.block_rows < self.order + 1:
            raise ValueError("order must be positive and block rows >= order + 1")
        if not np.isfinite(self.sample_time_s) or self.sample_time_s <= 0:
            raise ValueError("sample time must be finite and positive")


@dataclass(frozen=True)
class Plant:
    A: np.ndarray
    B: np.ndarray
    C: np.ndarray
    D: np.ndarray


def simulate(plant: Plant, inputs: np.ndarray, process_noise_sd: float = 0.0,
             measurement_noise_sd: float = 0.0, seed: int = 1) -> tuple[np.ndarray, np.ndarray]:
    u = _data_matrix(inputs, "inputs")
    n = plant.A.shape[0]
    m = plant.B.shape[1]
    p = plant.C.shape[0]
    if plant.A.shape != (n, n) or plant.B.shape != (n, m) \
            or plant.C.shape != (p, n) or plant.D.shape != (p, m):
        raise ValueError("incompatible plant matrix dimensions")
    if u.shape[1] != m or min(process_noise_sd, measurement_noise_sd) < 0:
        raise ValueError("input dimension mismatch or negative noise level")
    rng = np.random.default_rng(seed)
    x = np.zeros((len(u), n), dtype=float)
    y = np.zeros((len(u), p), dtype=float)
    for k in range(len(u)):
        y[k] = plant.C @ x[k] + plant.D @ u[k]
        if measurement_noise_sd:
            y[k] += rng.normal(0.0, measurement_noise_sd, p)
        if k + 1 < len(u):
            x[k + 1] = plant.A @ x[k] + plant.B @ u[k]
            if process_noise_sd:
                x[k + 1] += rng.normal(0.0, process_noise_sd, n)
    return u.copy(), y


def synthetic_plant() -> Plant:
    """Return a stable two-state, two-input, two-output synthetic plant."""
    return Plant(
        A=np.array([[.82, .10], [-.05, .90]], dtype=float),
        B=np.array([[.20, .10], [.10, .25]], dtype=float),
        C=np.array([[1.0, .15], [-.20, .80]], dtype=float),
        D=np.array([[.03, .01], [.00, .02]], dtype=float),
    )


def synthetic_inputs(samples: int = 3000, seed: int = 142) -> np.ndarray:
    """Independent broadband inputs provide excitation for the demo only."""
    if samples < 100:
        raise ValueError("at least 100 samples are required for demo excitation")
    rng = np.random.default_rng(seed)
    raw = rng.choice(np.array([-1.0, 1.0]), size=(samples, 2))
    smooth = np.zeros_like(raw)
    smooth[0] = raw[0]
    for k in range(1, samples):
        smooth[k] = .6 * smooth[k - 1] + .4 * raw[k]
    return smooth


def block_hankel(data: np.ndarray, block_rows: int, start: int,
                 columns: int) -> np.ndarray:
    x = _data_matrix(data, "data")
    if block_rows < 1 or start < 0 or columns < 1 \
            or start + block_rows + columns - 1 > len(x):
        raise ValueError("requested block-Hankel window exceeds data bounds")
    return np.vstack([x[start + r:start + r + columns].T for r in range(block_rows)])


def _data_matrix(value: np.ndarray, label: str) -> np.ndarray:
    x = np.asarray(value, dtype=float)
    if x.ndim == 1:
        x = x[:, None]
    if x.ndim != 2 or not np.isfinite(x).all() or x.shape[1] < 1:
        raise ValueError(f"{label} must be a finite 1D or 2D numeric array")
    return x


def _spread(values: np.ndarray, label: str) -> np.ndarray:
    """Standard deviation of each channel. A channel that never changes carries no information."""
    spread = values.std(axis=0)
    flat = np.flatnonzero(spread <= 1e-9 * np.maximum(1e-300, np.abs(values).max(axis=0)))
    if len(flat):
        raise ValueError(f"{label} {', '.join(str(k + 1) for k in flat)} never changes, so nothing can be learned from it")
    return spread


def identify_n4sid(inputs: np.ndarray, outputs: np.ndarray, config: Config = Config()) -> dict[str, Any]:
    """Estimate a state-space model x+ = A x + B (u - u0), y = y0 + C x + D (u - u0).

    Averages u0 and y0 are removed first, and each channel is scaled by its spread. Future outputs are projected
    onto the past along the future inputs. An SVD of the result gives the states, and least squares the matrices.
    """
    u_raw, y_raw = _data_matrix(inputs, "inputs"), _data_matrix(outputs, "outputs")
    if len(u_raw) != len(y_raw):
        raise ValueError("input and output logs must have the same number of samples")
    m, p, s, order = u_raw.shape[1], y_raw.shape[1], config.block_rows, config.order
    ncols = len(u_raw) - 2 * s + 1
    if ncols < max(20, 4 * (m + p) * s):
        raise ValueError("insufficient samples for selected channels and block rows")
    u_scale, y_scale = _spread(u_raw, "input"), _spread(y_raw, "output")
    u_mean, y_mean = u_raw.mean(axis=0), y_raw.mean(axis=0)
    u, y = (u_raw - u_mean) / u_scale, (y_raw - y_mean) / y_scale

    everything = block_hankel(u, 2 * s, 0, ncols)
    excitation = np.linalg.svd(everything, compute_uv=False)
    if excitation[-1] < EXCITATION_MIN * excitation[0]:
        raise ValueError("the inputs do not move enough, or not independently, to tell their effects apart")
    uf, yf = everything[m * s:], block_hankel(y, s, s, ncols)
    past = np.vstack((everything[:m * s], block_hankel(y, s, 0, ncols)))
    # Regress future outputs on past and future inputs together; keep the part explained by the past.
    weights = np.linalg.lstsq(np.vstack((past, uf)).T, yf.T, rcond=1e-10)[0].T
    left, singular, right = np.linalg.svd(weights[:, :len(past)] @ past, full_matrices=False)
    if order > p * (s - 1) or singular[order - 1] <= 1e-9 * singular[0]:
        raise ValueError("the data show fewer independent states than the requested order")

    root = np.sqrt(singular[:order])
    states = (root[:, None] * right[:order]).T  # state k belongs to sample s + k
    u_now, y_now = u[s:s + ncols], y[s:s + ncols]
    cd = np.linalg.lstsq(np.column_stack((states, u_now)), y_now, rcond=None)[0].T
    ab = np.linalg.lstsq(np.column_stack((states[:-1], u_now[:-1])), states[1:], rcond=None)[0].T
    A, B = ab[:, :order], ab[:, order:] / u_scale
    C, D = cd[:, :order] * y_scale[:, None], cd[:, order:] * y_scale[:, None] / u_scale
    output_error = (y_now - np.column_stack((states, u_now)) @ cd.T) * y_scale
    state_error = states[1:] - np.column_stack((states[:-1], u_now[:-1])) @ ab.T
    covariance = np.cov(np.column_stack((state_error, output_error[:-1])), rowvar=False)
    return {
        "A": A, "B": B, "C": C, "D": D, "input_mean": u_mean, "output_mean": y_mean,
        "Q": covariance[:order, :order], "S": covariance[:order, order:], "R": covariance[order:, order:],
        "singular_values": singular,
        "suggested_order": suggest_order(singular, min(p * (s - 1), 12)),
        "states": states, "output_residuals": output_error, "state_residuals": state_error,
        "sample_time_s": config.sample_time_s, "block_rows": s, "order": order,
        "input_count": m, "output_count": p, "sample_count": len(u), "projection_column_count": ncols,
        "one_step_rmse_by_channel": np.sqrt(np.mean(output_error**2, axis=0)),
        "spectral_radius": float(np.max(np.abs(np.linalg.eigvals(A)))),
    }


def suggest_order(singular: np.ndarray, most: int) -> int:
    """Order before the largest relative drop in the singular values. Only a hint."""
    values = np.maximum(singular[:most + 1], 1e-9 * singular[0])
    return int(np.argmax(values[:-1] / values[1:])) + 1


def predict(model: dict[str, Any], inputs: np.ndarray, outputs: np.ndarray, settle: int) -> np.ndarray:
    """Outputs of the model from the inputs alone. The unknown starting state is fitted to the first `settle` outputs."""
    u = _data_matrix(inputs, "inputs") - model["input_mean"]
    y = _data_matrix(outputs, "outputs") - model["output_mean"]
    A, B, C, D = (np.asarray(model[k]) for k in "ABCD")
    if not A.shape[0] < settle <= len(u):
        raise ValueError("settle must exceed the order and fit in the data")
    forced, free = np.empty((len(u), len(C))), np.empty((len(u), len(C), len(A)))
    x, power = np.zeros(len(A)), np.eye(len(A))
    for k in range(len(u)):
        forced[k], free[k] = C @ x + D @ u[k], C @ power
        x, power = A @ x + B @ u[k], A @ power
    start = np.linalg.lstsq(free[:settle].reshape(-1, len(A)), (y - forced)[:settle].ravel(), rcond=None)[0]
    return forced + free @ start + model["output_mean"]


def fit_percent(measured: np.ndarray, predicted: np.ndarray) -> np.ndarray:
    """100 is perfect; 0 is no better than always answering with the average."""
    return 100 * (1 - np.linalg.norm(measured - predicted, axis=0) / np.linalg.norm(measured - measured.mean(axis=0), axis=0))


def identify_and_check(inputs: np.ndarray, outputs: np.ndarray, config: Config = Config(), learn: float = 0.7) -> dict[str, Any]:
    """Learn from the first part of the log and test on the rest, which the model has not seen."""
    u, y = _data_matrix(inputs, "inputs"), _data_matrix(outputs, "outputs")
    if not 0.3 <= learn <= 0.95:
        raise ValueError("learn must be between 0.3 and 0.95")
    if len(u) != len(y):
        raise ValueError("input and output logs must have the same number of samples")
    cut, settle = int(learn * len(u)), 2 * config.block_rows
    if len(u) - cut < 3 * settle:
        raise ValueError("too few samples left to test the model")
    model = identify_n4sid(u[:cut], y[:cut], config)
    predicted = predict(model, u[cut:], y[cut:], settle)
    model.update({"learned_samples": cut, "test_samples": len(u) - cut - settle, "test_predicted": predicted,
                  "test_fit_percent": fit_percent(y[cut + settle:], predicted[settle:]),
                  "test_rmse_by_channel": np.sqrt(np.mean((y[cut + settle:] - predicted[settle:])**2, axis=0))})
    return model


def read_csv_log(path: str | Path, input_columns: list[str],
                 output_columns: list[str]) -> tuple[np.ndarray, np.ndarray]:
    if not input_columns or not output_columns or set(input_columns) & set(output_columns):
        raise ValueError("provide distinct nonempty input and output column names")
    with Path(path).open(newline="") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or [])
        missing = (set(input_columns) | set(output_columns)) - fields
        if missing:
            raise ValueError(f"CSV is missing columns: {', '.join(sorted(missing))}")
        rows = list(reader)
    if not rows:
        raise ValueError("CSV contains no data rows")
    try:
        u = np.array([[float(row[c]) for c in input_columns] for row in rows])
        y = np.array([[float(row[c]) for c in output_columns] for row in rows])
    except (TypeError, ValueError) as exc:
        raise ValueError("selected CSV columns must contain numeric values") from exc
    return _data_matrix(u, "CSV inputs"), _data_matrix(y, "CSV outputs")


def load_scenario(path: str | Path) -> tuple[str, Plant, np.ndarray, np.ndarray, Config]:
    data = json.loads(Path(path).read_text())
    plant = Plant(**{k: np.asarray(v, dtype=float) for k, v in data["plant"].items()})
    cfg = Config(**data.get("identification", {}))
    u, y = simulate(plant, synthetic_inputs(data["samples"], data.get("seed", 142)),
                    data.get("process_noise_sd", .002),
                    data.get("measurement_noise_sd", .005), data.get("seed", 142))
    # Real logs sit around a working point.
    u, y = u + np.asarray(data.get("input_level", 0.0)), y + np.asarray(data.get("output_level", 0.0))
    return str(data["name"]), plant, u, y, cfg

