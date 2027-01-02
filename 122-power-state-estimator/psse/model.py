from __future__ import annotations

from dataclasses import dataclass, field
import math

import numpy as np

KINDS = ("vm", "va", "pinj", "qinj", "pflow", "qflow")
UNCHECKED = 1e-6  # share of its own error that a reading must show before it can be checked at all
LOOSEST = 0.5  # largest believable standard deviation of a voltage (per unit) or angle (rad)


@dataclass(frozen=True)
class Branch:
    f: int
    t: int
    r: float
    x: float
    b: float = 0.0


@dataclass(frozen=True)
class Measurement:
    """A flow is metered at bus `f`, towards bus `t`. Parallel lines also need `branch`, the line's place in the list."""
    kind: str
    value: float
    variance: float
    bus: int | None = None
    f: int | None = None
    t: int | None = None
    source: str = "SCADA"
    name: str = ""
    branch: int | None = None


@dataclass
class Estimate:
    voltage: np.ndarray
    angle_rad: np.ndarray
    measurements: list[Measurement]
    residual: np.ndarray
    normalized_residual: np.ndarray  # zero for readings that cannot be checked
    iterations: int
    rejected: list[str]
    covariance: np.ndarray
    unchecked: list[str] = field(default_factory=list)  # no other reading confirms these
    suspects: list[str] = field(default_factory=list)  # still do not fit, but could not be settled


class UnobservableError(ValueError):
    pass


class ConvergenceError(RuntimeError):
    pass


class Grid:
    def __init__(self, n_bus: int, branches: list[Branch], reference: int = 0):
        if n_bus < 2 or not 0 <= reference < n_bus:
            raise ValueError("invalid bus count/reference")
        self.n, self.reference, self.branches = n_bus, reference, list(branches)
        self.ybus = np.zeros((n_bus, n_bus), dtype=complex)
        self.ends: list[dict[int, np.ndarray]] = []  # for each line: bus -> row giving the current into the line there
        for br in self.branches:
            values_ok = all(math.isfinite(v) for v in (br.r, br.x, br.b))
            if not values_ok or br.f == br.t or not (0 <= br.f < n_bus and 0 <= br.t < n_bus) or br.r < 0 or br.x <= 0 or br.b < 0:
                raise ValueError("invalid branch data")
            series, shunt = 1 / complex(br.r, br.x), 1j * br.b / 2
            ends = {}
            for here, there in ((br.f, br.t), (br.t, br.f)):
                row = np.zeros(n_bus, dtype=complex)
                row[here], row[there] = series + shunt, -series
                self.ybus[here] += row
                ends[here] = row
            self.ends.append(ends)
        reached, frontier = {reference}, [reference]
        while frontier:
            here = frontier.pop()
            for br in self.branches:
                for a, b in ((br.f, br.t), (br.t, br.f)):
                    if a == here and b not in reached:
                        reached.add(b)
                        frontier.append(b)
        if len(reached) != n_bus:
            raise ValueError("network is disconnected")
        self.state_size = 2 * n_bus - 1
        self.angle_buses = [i for i in range(n_bus) if i != reference]

    def unpack(self, x):
        angle = np.zeros(self.n)
        angle[self.angle_buses] = x[:self.n - 1]
        return x[self.n - 1:], angle

    def pack(self, voltage, angle):
        return np.r_[angle[self.angle_buses], voltage]

    def check(self, m: Measurement) -> None:
        if m.kind not in KINDS:
            raise ValueError(f"unknown measurement kind {m.kind}")
        if not math.isfinite(m.variance) or m.variance <= 0:
            raise ValueError(f"{m.name or m.kind}: variance must be positive")
        if not math.isfinite(m.value):
            raise ValueError(f"{m.name or m.kind}: reading is missing")
        if m.kind in ("pflow", "qflow"):
            self._row(m)
        elif isinstance(m.bus, bool) or not isinstance(m.bus, (int, np.integer)) or not 0 <= m.bus < self.n:
            raise ValueError(f"{m.name or m.kind}: no such bus")

    def _row(self, m: Measurement) -> tuple[int, np.ndarray]:
        """Bus and current row of a power measurement."""
        if m.kind in ("pinj", "qinj"):
            return m.bus, self.ybus[m.bus]
        fits = [k for k, br in enumerate(self.branches) if {br.f, br.t} == {m.f, m.t} and m.branch in (None, k)]
        if len(fits) != 1:
            raise ValueError(f"{m.name or m.kind}: " + ("no such line" if not fits else "parallel lines, say which with 'branch'"))
        return m.f, self.ends[fits[0]][m.f]

    def evaluate(self, x, measurements) -> tuple[np.ndarray, np.ndarray]:
        """What each meter should read, and how that changes with each part of the state."""
        v, angle = self.unpack(x)
        turn = np.exp(1j * angle)
        phasor = v * turn
        # Change of each bus phasor with its own angle and with its own magnitude.
        change = np.hstack([(np.diag(1j * phasor))[:, self.angle_buses], np.diag(turn)])
        value, slope = np.empty(len(measurements)), np.zeros((len(measurements), self.state_size))
        for i, m in enumerate(measurements):
            if m.kind == "vm":
                value[i], slope[i, self.n - 1 + m.bus] = v[m.bus], 1.0
            elif m.kind == "va":
                value[i] = angle[m.bus]
                if m.bus != self.reference:
                    slope[i, self.angle_buses.index(m.bus)] = 1.0
            else:
                bus, row = self._row(m)
                current = row @ phasor
                power = phasor[bus] * np.conj(current)
                power_slope = change[bus] * np.conj(current) + phasor[bus] * np.conj(row @ change)
                value[i] = power.real if m.kind[0] == "p" else power.imag
                slope[i] = power_slope.real if m.kind[0] == "p" else power_slope.imag
        return value, slope

    def predict(self, x, m: Measurement) -> float:
        return float(self.evaluate(x, [m])[0][0])

    def jacobian(self, x, measurements) -> np.ndarray:
        return self.evaluate(x, measurements)[1]


def _residual(z, value, angles):
    r = z - value
    r[angles] = (r[angles] + np.pi) % (2 * np.pi) - np.pi
    return r


def _label(m: Measurement, i: int) -> str:
    return m.name or f"{m.kind}[{i}]"


def wls(grid: Grid, measurements: list[Measurement], initial=None, max_iter: int = 200, tol: float = 1e-8) -> Estimate:
    if not measurements:
        raise ValueError("no measurements")
    for m in measurements:
        grid.check(m)
    x = np.array(initial, dtype=float) if initial is not None else np.r_[np.zeros(grid.n - 1), np.ones(grid.n)]
    z = np.array([m.value for m in measurements], dtype=float)
    sigma = np.sqrt([m.variance for m in measurements])
    angles = np.array([m.kind == "va" for m in measurements])
    if len(measurements) < grid.state_size:
        raise UnobservableError("fewer readings than unknowns")
    for iteration in range(1, max_iter + 1):
        value, slope = grid.evaluate(x, measurements)
        weighted = slope / sigma[:, None]
        error = _residual(z, value, angles) / sigma
        if np.linalg.matrix_rank(weighted / np.maximum(np.linalg.norm(weighted, axis=0), 1e-300), tol=1e-8) < grid.state_size:
            raise UnobservableError("the readings do not determine every voltage and angle")
        step = np.linalg.lstsq(weighted, error, rcond=None)[0]
        cost, scale = float(error @ error), 1.0
        # Shorten a step that makes the fit worse; large errors can otherwise throw it off.
        while scale > 1e-4:
            trial = x + scale * step
            new = _residual(z, grid.evaluate(trial, measurements)[0], angles) / sigma
            if float(new @ new) <= cost * (1 + 1e-9) + 1e-12:
                break
            scale /= 2
        x = trial
        if np.max(np.abs(step)) < tol:
            break
    else:
        raise ConvergenceError(f"no answer after {max_iter} steps; the last one was still {np.max(np.abs(step)):.2g}")
    value, slope = grid.evaluate(x, measurements)
    residual = _residual(z, value, angles)
    q, upper = np.linalg.qr(slope / sigma[:, None])
    inverse = np.linalg.inv(upper)
    covariance = inverse @ inverse.T
    if np.sqrt(np.max(np.diag(covariance))) > LOOSEST:
        raise UnobservableError("the readings barely determine some voltage or angle")
    # Share of its own error that shows up in a reading's residual. Zero means no other reading confirms it.
    visible = 1 - np.sum(q * q, axis=1)
    checked = visible > UNCHECKED
    normalized = np.zeros(len(z))
    normalized[checked] = np.abs(residual[checked]) / (sigma[checked] * np.sqrt(visible[checked]))
    voltage, angle = grid.unpack(x)
    return Estimate(voltage, angle, list(measurements), residual, normalized, iteration, [], covariance,
                    [_label(m, i) for i, m in enumerate(measurements) if not checked[i]])


def robust_estimate(grid: Grid, measurements: list[Measurement], threshold: float = 3.0, max_rejections: int = 3) -> Estimate:
    """Remove the reading that fits worst, one at a time, until all fit. What cannot be settled is listed in `suspects`."""
    if not threshold > 0 or max_rejections < 0:
        raise ValueError("threshold must be positive and max_rejections not negative")
    active, rejected = list(measurements), []
    while True:
        result = wls(grid, active)
        result.rejected = rejected
        fit = result.normalized_residual
        worst = float(np.max(fit))
        if worst <= threshold:
            return result
        # Two readings that confirm only each other fit equally badly. Nothing tells which one is wrong.
        equal = [i for i in range(len(active)) if fit[i] > worst * (1 - 1e-6)]
        if len(rejected) < max_rejections and len(equal) == 1:
            rest = active[:equal[0]] + active[equal[0] + 1:]
            try:
                wls(grid, rest)
            except (UnobservableError, ConvergenceError):
                pass
            else:
                rejected = rejected + [_label(active[equal[0]], equal[0])]
                active = rest
                continue
        result.suspects = [_label(active[i], i) for i in range(len(active)) if fit[i] > threshold]
        return result
