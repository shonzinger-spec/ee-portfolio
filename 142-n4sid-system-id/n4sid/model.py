"""Block-Hankel N4SID-style subspace identification for discrete MIMO data."""

from __future__ import annotations

from dataclasses import dataclass
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    order: int = 2
    block_rows: int = 12
    sample_time_s: float = 0.01

    def __post_init__(self) -> None:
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


def identify_n4sid(inputs: np.ndarray, outputs: np.ndarray,
                   config: Config = Config()) -> dict[str, Any]:
    """Estimate an N4SID-style realization using an explicit oblique projection.

    Future outputs are regressed onto concatenated past I/O and future inputs.
    The part explained by past I/O is projected, then factored by SVD to obtain
    an extended observability basis and aligned latent state sequence.
    """
    u = _data_matrix(inputs, "inputs")
    y = _data_matrix(outputs, "outputs")
    if len(u) != len(y):
        raise ValueError("input and output logs must have the same number of samples")
    m, p = u.shape[1], y.shape[1]
    s = config.block_rows
    ncols = len(u) - 2 * s + 1
    if ncols < max(20, 2 * (m + p) * s):
        raise ValueError("insufficient samples for selected channels and block rows")

    up = block_hankel(u, s, 0, ncols)
    yp = block_hankel(y, s, 0, ncols)
    uf = block_hankel(u, s, s, ncols)
    yf = block_hankel(y, s, s, ncols)
    wp = np.vstack((up, yp))
    # Form the exact oblique projection onto row(Wp) along row(Uf) without an
    # N-by-N projector. V contains an orthonormal basis for row(Uf), so right
    # multiplication by (I - V.T @ V) removes future-input directions.
    _, uf_singular, uf_vt = np.linalg.svd(uf, full_matrices=False)
    uf_tol = np.finfo(float).eps * max(uf.shape) * uf_singular[0]
    uf_rank = int(np.count_nonzero(uf_singular > uf_tol))
    uf_basis = uf_vt[:uf_rank]
    yf_perp = yf - (yf @ uf_basis.T) @ uf_basis
    wp_perp = wp - (wp @ uf_basis.T) @ uf_basis
    gram = wp_perp @ wp.T
    projected_past = yf_perp @ wp_perp.T @ np.linalg.pinv(gram) @ wp
    left, singular, right_t = np.linalg.svd(projected_past, full_matrices=False)
    order = config.order
    if order > min(left.shape[1], right_t.shape[0], p * s - p):
        raise ValueError("requested order exceeds observable SVD subspace")
    retained = singular[:order]
    if not np.all(np.isfinite(retained)) or retained[-1] <= np.finfo(float).eps * singular[0]:
        raise ValueError("requested order has a numerically unresolved singular value")

    root = np.sqrt(retained)
    observability = left[:, :order] * root[None, :]
    states = root[:, None] * right_t[:order, :]
    # Regression state timing aligns each column with the first future output,
    # at sample s + column. C/D and A/B share that same sample convention.
    start = s
    y_aligned = y[start:start + ncols]
    u_aligned = u[start:start + ncols]
    cd_fit, _, _, _ = np.linalg.lstsq(np.column_stack((states.T, u_aligned)),
                                      y_aligned, rcond=None)
    cd_fit = cd_fit.T
    C = cd_fit[:, :order]
    D = cd_fit[:, order:]
    ab_fit, _, _, _ = np.linalg.lstsq(np.column_stack((states[:, :-1].T,
                                                       u_aligned[:-1])),
                                      states[:, 1:].T, rcond=None)
    ab_fit = ab_fit.T
    A = ab_fit[:, :order]
    B = ab_fit[:, order:]

    predicted = states.T @ C.T + u_aligned @ D.T
    ey = y_aligned - predicted
    predicted_next = states[:, :-1].T @ A.T + u_aligned[:-1] @ B.T
    ex = states[:, 1:].T - predicted_next
    joint = np.column_stack((ex, ey[:-1]))
    covariance = np.cov(joint, rowvar=False, ddof=1)
    Q = covariance[:order, :order]
    S = covariance[:order, order:]
    R = covariance[order:, order:]
    rmse = np.sqrt(np.mean(ey ** 2, axis=0))
    return {
        "A": A, "B": B, "C": C, "D": D,
        "Q": Q, "S": S, "R": R,
        "singular_values": singular,
        "extended_observability": observability,
        "states": states.T,
        "aligned_inputs": u_aligned,
        "aligned_outputs": y_aligned,
        "output_residuals": ey,
        "state_residuals": ex,
        "sample_time_s": config.sample_time_s,
        "block_rows": s,
        "order": order,
        "input_count": m,
        "output_count": p,
        "sample_count": len(u),
        "projection_column_count": ncols,
        "output_rmse_by_channel": rmse,
        "output_rmse": float(np.sqrt(np.mean(ey ** 2))),
        "spectral_radius": float(np.max(np.abs(np.linalg.eigvals(A)))),
    }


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
    try:
        u = np.array([[float(row[c]) for c in input_columns] for row in rows])
        y = np.array([[float(row[c]) for c in output_columns] for row in rows])
    except (TypeError, ValueError) as exc:
        raise ValueError("selected CSV columns must contain numeric values") from exc
    if len(rows) == 0:
        raise ValueError("CSV contains no data rows")
    return _data_matrix(u, "CSV inputs"), _data_matrix(y, "CSV outputs")


def load_scenario(path: str | Path) -> tuple[str, Plant, np.ndarray, np.ndarray, Config]:
    data = json.loads(Path(path).read_text())
    plant = Plant(**{k: np.asarray(v, dtype=float) for k, v in data["plant"].items()})
    cfg = Config(**data.get("identification", {}))
    u, y = simulate(plant, synthetic_inputs(data["samples"], data.get("seed", 142)),
                    data.get("process_noise_sd", .002),
                    data.get("measurement_noise_sd", .005), data.get("seed", 142))
    return str(data["name"]), plant, u, y, cfg

