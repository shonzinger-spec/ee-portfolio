"""Gain-scheduled PID control of a dimensionless variable-head pump plant."""

from __future__ import annotations

from dataclasses import dataclass, fields
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

MAX_FLOW = 1.4  # steady flow at full command


@dataclass(frozen=True)
class Config:
    dt_s: float = .002
    duration_s: float = 18.0
    schedule_points: int = 9
    target_lambda_s: float = .2  # time constant of the response that both controllers aim for
    derivative_filter_fraction: float = .1
    command_min: float = 0.0
    command_max: float = 1.0
    reference_min: float = .1
    reference_max: float = 1.15

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{item.name} must be a finite number")
        if min(self.dt_s, self.duration_s, self.target_lambda_s) <= 0 or self.dt_s > self.target_lambda_s / 10:
            raise ValueError("times must be positive and dt_s at most a tenth of target_lambda_s")
        if self.schedule_points != int(self.schedule_points) or self.schedule_points < 3:
            raise ValueError("schedule_points must be a whole number of at least 3")
        if not 0 <= self.command_min < self.command_max <= 1:
            raise ValueError("normalized command bounds must lie within [0, 1]")
        if not 0 < self.reference_min < self.reference_max < MAX_FLOW:
            raise ValueError("reference range must be inside the modeled pump envelope")
        if not 0 < self.derivative_filter_fraction <= 1:
            raise ValueError("derivative_filter_fraction must be in (0, 1]")


@dataclass(frozen=True)
class Schedule:
    reference: np.ndarray
    kp: np.ndarray
    ki: np.ndarray
    kd: np.ndarray


def steady_flow(command: float) -> float:
    return (1.9 - .5 * command) * command


def inverse_steady_flow(reference: float) -> float:
    """Command that holds this flow."""
    if not 0 <= reference <= MAX_FLOW:
        raise ValueError("reference is outside the virtual pump's steady-flow range")
    return 1.9 - math.sqrt(1.9**2 - 2 * reference)


def actuator_time_constant(command: float) -> float:
    return .08 + .25 * command


def flow_time_constant(command: float) -> float:
    return .18 + 1.20 * command


def zero_time_constant(command: float) -> float:
    return .03 + .18 * command


def tune(reference: float, cfg: Config) -> tuple[float, float, float]:
    """PID gains for the pump's gain and two time constants at this flow (internal model control)."""
    u = inverse_steady_flow(reference)
    slope, fast, slow = 1.9 - u, actuator_time_constant(u), flow_time_constant(u)
    kp = (fast + slow) / (slope * cfg.target_lambda_s)
    return kp, kp / (fast + slow), kp * fast * slow / (fast + slow)


def build_schedule(cfg: Config) -> Schedule:
    reference = np.linspace(cfg.reference_min, cfg.reference_max, int(cfg.schedule_points))
    return Schedule(reference, *np.array([tune(r, cfg) for r in reference]).T)


def interpolate_schedule(schedule: Schedule, reference: float) -> tuple[float, float, float]:
    if not schedule.reference[0] <= reference <= schedule.reference[-1]:
        raise ValueError("reference is outside the gain schedule")
    return tuple(float(np.interp(reference, schedule.reference, v)) for v in (schedule.kp, schedule.ki, schedule.kd))


class PID:
    """Follows a smoothed target: the model gives the command, and the PID corrects what the model gets wrong."""

    def __init__(self, cfg: Config, schedule: Schedule, fixed_gains: tuple[float, float, float] | None = None):
        self.cfg, self.schedule, self.fixed_gains = cfg, schedule, fixed_gains
        self.target = self.integral = self.derivative = self.last_error = 0.0

    def step(self, reference: float, measurement: float, dt: float) -> dict[str, float]:
        kp, ki, kd = self.fixed_gains or interpolate_schedule(self.schedule, reference)
        hold = inverse_steady_flow(self.target)
        slope = 1.9 - hold
        lag = actuator_time_constant(hold) + flow_time_constant(hold) - zero_time_constant(hold)
        # The target moves no faster than the pump can with its command at a limit.
        low, high = ((limit - hold) * slope / lag for limit in (self.cfg.command_min, self.cfg.command_max))
        rate = min(max((reference - self.target) / self.cfg.target_lambda_s, low), high)
        feedforward = hold + lag * rate / slope
        self.target += dt * rate
        error = self.target - measurement
        smoothing = max(self.cfg.derivative_filter_fraction * kd / kp, dt)
        self.derivative += dt / (smoothing + dt) * ((error - self.last_error) / dt - self.derivative)
        self.last_error = error
        wanted = feedforward + kp * error + self.integral + kd * self.derivative
        command = min(max(wanted, self.cfg.command_min), self.cfg.command_max)
        if command == wanted or (wanted - command) * error < 0:  # at a limit, only learn what leads away from it
            self.integral += dt * ki * error
        return {"command": command, "unsaturated": wanted, "target": self.target, "kp": kp, "ki": ki, "kd": kd,
                "feedforward": feedforward, "integral": self.integral}


TRACE = ("time_s", "reference", "flow", "actuator", "command", "disturbance", "kp", "ki", "kd", "unsaturated_command", "target")


def _check(cfg: Config, segments: list[dict], disturbances: list[dict]) -> None:
    starts = [s["start_s"] for s in segments]
    if not starts or starts[0] != 0 or any(not a < b for a, b in zip(starts, starts[1:])) or starts[-1] >= cfg.duration_s:
        raise ValueError("reference segments must start at zero, rise in time and begin before the end")
    for s in segments:
        if not cfg.reference_min <= s["reference"] <= cfg.reference_max:
            raise ValueError("segment reference lies outside gain schedule")
    for d in disturbances:
        if not math.isfinite(d["amplitude"]) or not 0 <= d["start_s"] < d["end_s"] <= cfg.duration_s:
            raise ValueError("disturbance needs a finite amplitude and a start before its end, within the run")


def simulate(cfg: Config, segments: list[dict[str, float]], disturbances: list[dict[str, float]] | None = None,
             fixed_gains: tuple[float, float, float] | None = None, sensor_noise: float = 0.0, seed: int = 146) -> dict[str, Any]:
    disturbances = disturbances or []
    _check(cfg, segments, disturbances)
    schedule = build_schedule(cfg)
    pid = PID(cfg, schedule, fixed_gains)
    dt, actuator, flow, rows = cfg.dt_s, 0.0, 0.0, []
    noise = np.random.default_rng(seed).normal(0, sensor_noise, round(cfg.duration_s / dt))
    samples = lambda seconds: round(seconds / dt)
    for k in range(samples(cfg.duration_s)):
        reference = [s["reference"] for s in segments if samples(s["start_s"]) <= k][-1]
        disturbance = sum(d["amplitude"] for d in disturbances if samples(d["start_s"]) <= k < samples(d["end_s"]))
        c = pid.step(reference, flow + noise[k], dt)
        rows.append((k * dt, reference, flow, actuator, c["command"], disturbance, c["kp"], c["ki"], c["kd"], c["unsaturated"], c["target"]))
        actuator_rate = (c["command"] - actuator) / actuator_time_constant(actuator)
        flow_rate = (steady_flow(actuator) + zero_time_constant(actuator) * actuator_rate + disturbance - flow) / flow_time_constant(actuator)
        actuator += dt * actuator_rate
        flow += dt * flow_rate
    trace = np.array(rows)
    return {"trace": trace, "metrics": tracking_metrics(trace, cfg), "steps": step_metrics(trace, segments, disturbances, cfg), "schedule": schedule}


def tracking_metrics(trace: np.ndarray, cfg: Config) -> dict[str, float]:
    error, command = trace[:, 1] - trace[:, 2], trace[:, 4]
    return {"rmse": float(np.sqrt(np.mean(error**2))), "mae": float(np.mean(np.abs(error))), "peak_abs_error": float(np.max(np.abs(error))),
            "command_saturation_fraction": float(np.mean((command <= cfg.command_min) | (command >= cfg.command_max))),
            "final_abs_error": float(abs(error[-1]))}


def step_metrics(trace: np.ndarray, segments: list[dict], disturbances: list[dict], cfg: Config, band: float = .02) -> list[dict]:
    """For each change of the reference: overshoot and time to stay within the band, judged before any disturbance."""
    rows = []
    for i, s in enumerate(segments):
        later = [x["start_s"] for x in segments[i + 1:i + 2]] + [d["start_s"] for d in disturbances if d["start_s"] > s["start_s"]]
        end = min([*later, cfg.duration_s])
        part = trace[round(s["start_s"] / cfg.dt_s):round(end / cfg.dt_s)]
        before = segments[i - 1]["reference"] if i else 0.0
        direction = 1 if s["reference"] > before else -1
        away = part[:, 2] - s["reference"]
        outside = np.flatnonzero(np.abs(away) > band)
        settled = outside[-1] + 1 if len(outside) else 0
        rows.append({"start_s": s["start_s"], "from": before, "to": s["reference"], "overshoot": max(0.0, float(np.max(direction * away))),
                     "settling_time_s": None if settled == len(part) else float(settled * cfg.dt_s), "observed_s": float(end - s["start_s"])})
    return rows


def command_jitter(cfg: Config, segments: list[dict], fixed_gains=None, flow_below: float = .35, sensor_noise: float = .002) -> float:
    """How much sensor noise shakes the command at low flow, as a multiple of the noise."""
    quiet, noisy = (simulate(cfg, segments, fixed_gains=fixed_gains, sensor_noise=n)["trace"] for n in (0.0, sensor_noise))
    calm = (quiet[:, 1] < flow_below) & (np.abs(quiet[:, 2] - quiet[:, 1]) < .05)
    return float(np.std(noisy[calm, 4] - quiet[calm, 4]) / sensor_noise)


def load_scenario(path: str | Path) -> tuple[str, Config, list[dict[str, float]], list[dict[str, float]]]:
    data = json.loads(Path(path).read_text())
    return str(data["name"]), Config(**data.get("config", {})), data["segments"], data.get("disturbances", [])
