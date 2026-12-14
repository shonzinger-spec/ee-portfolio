"""Closed-loop scenarios: full circuit, offset starts, cross-track kick.

Speed policy: industrial AGVs slow for tight sections. The reference speed
is min(v_cruise, sqrt(a_lat_max / |curvature|)) evaluated at the tracker's
nearest path sample - the drive lag then decides whether the vehicle
actually ENTERS the corner at that speed (the negative gate removes the
lag, mutant M7, and the corner checks catch the overspeed).

Runs stop on DISTANCE TRAVELLED (odometry), not on wall time: the
convergence runs cover 40 m of path, the circuit run covers 1.15 laps.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .path import PathConfig, PathTracker, WarehousePath, build_warehouse_path
from .stanley import StanleyConfig, StanleyController
from .vehicle import KinematicBicycle, VehicleConfig


@dataclass
class RunResult:
    t_s: np.ndarray
    x_m: np.ndarray
    y_m: np.ndarray
    psi_rad: np.ndarray
    v_m_s: np.ndarray
    delta_rad: np.ndarray
    delta_cmd_rad: np.ndarray
    e_ct_m: np.ndarray                    # front-axle cross-track
    psi_e_rad: np.ndarray
    s_m: np.ndarray                       # nearest-point arc position
    v_ref_m_s: np.ndarray
    steer_saturated: np.ndarray
    laps: int
    distance_m: float                     # odometry travelled

    @property
    def n(self) -> int:
        return int(self.t_s.size)


def _speed_reference(path: WarehousePath, idx: int, v_cruise: float,
                     a_lat_max: float) -> float:
    curv = abs(float(path.curvature_rad_m[idx % path.n_samples]))
    if curv < 1e-6:
        return v_cruise
    return min(v_cruise, math.sqrt(a_lat_max / curv))


def run_circuit(path: WarehousePath,
                vehicle_cfg: VehicleConfig | None = None,
                stanley_cfg: StanleyConfig | None = None,
                path_cfg: PathConfig | None = None,
                v_cruise_m_s: float = 2.0,
                a_lat_max_m_s2: float = 0.5,
                start_offset_m: float = 0.0,      # lateral (+left)
                start_heading_off_rad: float = 0.0,
                target_distance_m: float | None = None,
                kick: tuple | None = None) -> RunResult:
    """Drive the circuit from (near) the start line for a set distance.

    `start_offset_m` shifts the initial pose laterally off the path
    (positive = left of the path); `start_heading_off_rad` yaws the nose.
    `kick = (at_distance_m, lateral_m)` teleport-translates the vehicle
    sideways mid-run (a pallet nudges the AGV). The default distance is
    1.15 laps; convergence runs pass an explicit smaller distance.
    """
    vc = vehicle_cfg or VehicleConfig()
    sc = stanley_cfg or StanleyConfig()
    pc = path_cfg or PathConfig()
    tracker = PathTracker(path, pc)
    controller = StanleyController(path, vc.wheelbase_m, sc, tracker)
    target = target_distance_m if target_distance_m is not None \
        else 1.15 * path.total_length_m

    tx0, ty0 = path.tangent(0)
    psi0 = math.atan2(ty0, tx0) + start_heading_off_rad
    nx0, ny0 = -ty0, tx0                    # left normal
    agv = KinematicBicycle(vc,
                           x_m=path.x_m[0] + nx0 * start_offset_m,
                           y_m=path.y_m[0] + ny0 * start_offset_m,
                           psi_rad=psi0, v_m_s=0.0)

    n_steps = int(math.ceil(target / (0.5 * vc.v_max_m_s * vc.dt_s))) + 400
    out = {k: np.empty(n_steps) for k in
           ("t", "x", "y", "psi", "v", "delta", "delta_cmd", "e_ct",
            "psi_e", "s", "v_ref")}
    sat = np.zeros(n_steps, dtype=bool)
    distance_traveled = 0.0
    kick_done = False
    n = 0
    while n < n_steps and distance_traveled < target:
        delta_cmd, e_ct, psi_e, idx = controller.command(
            agv.x, agv.y, agv.psi, agv.v)
        v_ref = _speed_reference(path, idx, v_cruise_m_s, a_lat_max_m_s2)
        out["t"][n] = n * vc.dt_s
        out["x"][n] = agv.x
        out["y"][n] = agv.y
        out["psi"][n] = agv.psi
        out["v"][n] = agv.v
        out["delta"][n] = agv.delta
        out["delta_cmd"][n] = delta_cmd
        out["e_ct"][n] = e_ct
        out["psi_e"][n] = psi_e
        out["s"][n] = (tracker.last_idx % path.n_samples) * path.arc_step_m
        out["v_ref"][n] = v_ref
        px, py = agv.x, agv.y
        _x, _y, _psi, _v, _d, saturated = agv.step(delta_cmd, v_ref)
        sat[n] = saturated
        distance_traveled += math.hypot(agv.x - px, agv.y - py)
        if kick is not None and not kick_done \
                and distance_traveled >= kick[0]:
            # lateral translate along the path's left normal
            txk, tyk = path.tangent(tracker.last_idx)
            agv.x += -tyk * kick[1]
            agv.y += txk * kick[1]
            kick_done = True
        n += 1

    return RunResult(
        t_s=out["t"][:n], x_m=out["x"][:n], y_m=out["y"][:n],
        psi_rad=out["psi"][:n], v_m_s=out["v"][:n],
        delta_rad=out["delta"][:n], delta_cmd_rad=out["delta_cmd"][:n],
        e_ct_m=out["e_ct"][:n], psi_e_rad=out["psi_e"][:n],
        s_m=out["s"][:n], v_ref_m_s=out["v_ref"][:n],
        steer_saturated=sat[:n], laps=tracker.laps,
        distance_m=distance_traveled,
    )


def run_offset_start(path: WarehousePath, offset_m: float,
                     vehicle_cfg=None, stanley_cfg=None, path_cfg=None,
                     cruise_m_s: float = 2.0):
    """Convergence run: start `offset_m` left of the path, cover 40 m."""
    return run_circuit(path, vehicle_cfg, stanley_cfg, path_cfg,
                       start_offset_m=offset_m,
                       target_distance_m=40.0, v_cruise_m_s=cruise_m_s)


def run_kick(path: WarehousePath, at_distance_m: float, lateral_m: float,
             vehicle_cfg=None, stanley_cfg=None, path_cfg=None):
    """Mid-route lateral kick (slip event) and the recovery that follows."""
    return run_circuit(path, vehicle_cfg, stanley_cfg, path_cfg,
                       kick=(at_distance_m, lateral_m),
                       target_distance_m=at_distance_m + 12.0)
