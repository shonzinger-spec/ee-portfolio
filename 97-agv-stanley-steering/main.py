"""AGV Stanley steering - validation script.

Runs the closed-loop scenarios on the simulated warehouse circuit and
prints one PASS/FAIL line per check with METRIC lines for every number the
README quotes. Figures land in docs/img/.

    python3 main.py

Everything is simulation: no vehicle, warehouse or safety system exists,
and nothing here is a claim about a real product or certification.
"""

from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agv_stanley import (  # noqa: E402
    PathConfig,
    StanleyConfig,
    VehicleConfig,
    build_warehouse_path,
    run_circuit,
    run_kick,
    run_offset_start,
)
from agv_stanley.path import PathTracker  # noqa: E402
from agv_stanley.stanley import StanleyController, wrap_pi  # noqa: E402

# --------------------------------------------------------------------------
# frozen configuration (the design constants the mutants are measured against)
# --------------------------------------------------------------------------
PATH_CFG = PathConfig()
PLANT_CFG = VehicleConfig()
CTRL_CFG = StanleyConfig()
PATH = build_warehouse_path(cfg=PATH_CFG)

V_CRUISE = 2.0                          # m/s warehouse cruise
A_LAT_MAX = 0.5                         # m/s^2 corner-speed policy
CONV_DIST_M = 12.0                      # S01: converge within this travel
CONV_THRESH_M = 0.02                    # S01: |e_ct| threshold
STAY_THRESH_M = 0.025                   # S01: and stay below this
KICK_AT_M, KICK_SIZE_M = 30.0, 0.5      # E04 slip event
REC_DIST_M = 10.0                       # E04: recover within this travel
CREEP_V = 0.0                           # E02: parked AGV
CREEP_E = 1.0                           # E02: 1 m of error at standstill
CREEP_DELTA_MAX_DEG = 75.0              # E02: bound with k_soft active


class Report:
    """One PASS/FAIL line per check, METRIC lines for the README numbers."""

    def __init__(self):
        self.results = []
        self.metrics = {}
        self.sections = 0

    def section(self, title):
        self.sections += 1
        print(f"\n[{self.sections}] {title}")

    def check(self, check_id, description, passed, detail):
        self.results.append((check_id, bool(passed)))
        print(f"  {check_id} {description:<52s} {detail:<46s} "
              f"{'PASS' if passed else 'FAIL'}")

    def metric(self, name, value):
        self.metrics[name] = float(value)
        print(f"    METRIC {name} = {value:.6g}")


def print_configuration():
    print("Configuration")
    print(f"  path: {PATH.n_samples} arc samples at {PATH_CFG.arc_step_m:.2f} m, "
          f"closed circuit {PATH.total_length_m:.1f} m, max |curvature| "
          f"{np.max(np.abs(PATH.curvature_rad_m)):.2f} 1/m "
          f"(min radius {1.0 / np.max(np.abs(PATH.curvature_rad_m)):.2f} m), "
          f"local search +/-{PATH_CFG.search_window_samples} samples")
    print(f"  vehicle: wheelbase {PLANT_CFG.wheelbase_m:.2f} m, v_max "
          f"{PLANT_CFG.v_max_m_s:.1f} m/s, drive lag {PLANT_CFG.tau_drive_s * 1e3:.0f} ms, "
          f"steer limit +/-{math.degrees(PLANT_CFG.steer_angle_max_rad):.0f} deg at "
          f"{math.degrees(PLANT_CFG.steer_rate_max_rad_s):.0f} deg/s, steer lag "
          f"{PLANT_CFG.tau_steer_s * 1e3:.0f} ms, 100 Hz")
    print(f"  stanley: k {CTRL_CFG.k_gain:.2f} 1/s, k_soft {CTRL_CFG.k_soft_m_s:.2f} m/s, "
          f"front-axle cross-track, speed policy sqrt({A_LAT_MAX:.1f}/|curv|) "
          f"capped at {V_CRUISE:.1f} m/s")
    print("  seeds: none - every scenario is deterministic")


def _convergence_travel(res: RunResult, thresh_m: float):
    """Distance travelled (m) until |e_ct| last touches the threshold."""
    above = np.where(np.abs(res.e_ct_m) >= thresh_m)[0]
    if above.size == 0:
        return 0.0
    return float(res.distance_m * (above[-1] + 1) / res.n)


def run_checks(make_plots=True):
    rep = Report()
    print("AGV Stanley steering 97 - main.py (synthetic AGV; simulation "
          "only, no hardware, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ================================================== 1 path map
    rep.section("Path map (spline circuit, arc table)")
    # M01: table fidelity - spline passes through every waypoint (max 1 mm)
    wps = PATH.x_m[:0]  # waypoint fidelity is checked on the dense spline
    from agv_stanley.path import WAREHOUSE_WAYPOINTS_M, _catmull_rom
    dense = _catmull_rom(WAREHOUSE_WAYPOINTS_M)
    # every waypoint must appear on the dense spline (it interpolates them)
    worst_wp = 0.0
    for wx, wy in WAREHOUSE_WAYPOINTS_M:
        d = np.min(np.hypot(dense[:, 0] - wx, dense[:, 1] - wy))
        worst_wp = max(worst_wp, float(d))
    rep.check("M01", "spline interpolates every waypoint",
              worst_wp <= 1e-6, f"worst waypoint miss {worst_wp * 1e3:.2e} m")
    rep.metric("path_waypoint_miss_m", worst_wp)

    # M02: arc table spacing uniform, curvature smooth, min radius drivable
    steps = np.diff(np.column_stack([PATH.x_m, PATH.y_m]), axis=0)
    step_norms = np.linalg.norm(steps, axis=1)
    max_curv = float(np.max(np.abs(PATH.curvature_rad_m)))
    steer_need = math.degrees(math.atan(PLANT_CFG.wheelbase_m * max_curv))
    rep.check("M02", "arc table uniform, corner inside steering limit",
              float(np.max(np.abs(step_norms - PATH_CFG.arc_step_m))) < 1e-3
              and steer_need <= math.degrees(PLANT_CFG.steer_angle_max_rad),
              f"step {np.min(step_norms) * 1e3:.1f}-{np.max(step_norms) * 1e3:.1f} mm, "
              f"min radius {1.0 / max_curv:.2f} m needs {steer_need:.1f} deg "
              f"(lim {math.degrees(PLANT_CFG.steer_angle_max_rad):.0f})")
    rep.metric("path_min_radius_m", 1.0 / max_curv)
    rep.metric("path_max_curvature_rad_m", max_curv)
    rep.metric("corner_steer_demand_deg", steer_need)

    # ================================================== 2 convergence
    rep.section("Cross-track convergence (1 m offsets, both sides)")
    conv = {}
    for off in (+1.0, -1.0):
        res = run_offset_start(PATH, off, PLANT_CFG, CTRL_CFG, PATH_CFG,
                               cruise_m_s=V_CRUISE)
        conv[off] = res
        d_conv = _convergence_travel(res, CONV_THRESH_M)
        tail = res.e_ct_m[(res.distance_m * np.arange(res.n)
                           / max(res.n, 1)) > d_conv] \
            if d_conv > 0 else res.e_ct_m
        tail = res.e_ct_m[int(res.n * d_conv / max(res.distance_m, 1e-9)):]
        stay = float(np.max(np.abs(tail))) if tail.size else 0.0
        rep.metric(f"converge_{int(off):+d}_m", d_conv)
        rep.metric(f"stay_max_{int(off):+d}_m", stay)
    d_l, d_r = conv[1.0], conv[-1.0]
    conv_l = _convergence_travel(d_l, CONV_THRESH_M)
    conv_r = _convergence_travel(d_r, CONV_THRESH_M)
    tail_l = d_l.e_ct_m[min(int(d_l.n * conv_l / max(d_l.distance_m, 1e-9)),
                            d_l.n):]
    tail_r = d_r.e_ct_m[min(int(d_r.n * conv_r / max(d_r.distance_m, 1e-9)),
                            d_r.n):]
    stay_l = float(np.max(np.abs(tail_l))) if tail_l.size else float("nan")
    stay_r = float(np.max(np.abs(tail_r))) if tail_r.size else float("nan")
    rep.check("S01", "1 m offsets converge and stay converged",
              conv_l <= CONV_DIST_M and conv_r <= CONV_DIST_M
              and stay_l == stay_l and stay_r == stay_r
              and stay_l <= STAY_THRESH_M and stay_r <= STAY_THRESH_M,
              f"+1 m: {conv_l:.1f} m then {stay_l * 1e3:.1f} mm max; "
              f"-1 m: {conv_r:.1f} m then {stay_r * 1e3:.1f} mm max "
              f"(lim {CONV_DIST_M:.0f} m, {STAY_THRESH_M * 1e3:.0f} mm)")
    sym = abs(conv_l - conv_r)
    rep.check("E01", "left/right convergence symmetric",
              sym <= 2.0, f"|{conv_l:.1f} - {conv_r:.1f}| = {sym:.2f} m (lim 2)")

    # ================================================== 3 full circuit
    rep.section("Full circuit tracking")
    circ = run_circuit(PATH, PLANT_CFG, CTRL_CFG, PATH_CFG,
                       v_cruise_m_s=V_CRUISE, a_lat_max_m_s2=A_LAT_MAX)
    mask = circ.s_m > 5.0                    # skip the start-line entry
    if int(np.sum(mask)) < 100:
        # the tracker lost the path entirely (mutant signatures M1/M2/M6/M9)
        rep.check("S03", "full lap tracked tightly", False,
                  f"vehicle lost: only {int(np.sum(mask))} on-path samples "
                  f"of {circ.n}, laps {circ.laps}")
        rep.metric("circuit_rms_e_ct_m", float("nan"))
        rep.metric("circuit_max_e_ct_m", float("nan"))
        rep.metric("circuit_distance_m", circ.distance_m)
        rms_ct, max_ct = float("nan"), float("nan")
    else:
        rms_ct = float(np.std(circ.e_ct_m[mask]))
        max_ct = float(np.max(np.abs(circ.e_ct_m[mask])))
        rep.check("S03", "full lap tracked tightly",
                  circ.laps == 1 and rms_ct <= 0.03 and max_ct <= 0.15,
                  f"laps {circ.laps}, RMS {rms_ct * 1e3:.2f} mm, max "
                  f"{max_ct * 1e3:.2f} mm over {circ.distance_m:.0f} m "
                  f"(lim 1 lap, 30 mm, 150 mm)")
        rep.metric("circuit_rms_e_ct_m", rms_ct)
        rep.metric("circuit_max_e_ct_m", max_ct)
        rep.metric("circuit_distance_m", circ.distance_m)

    # S02: heading error on the SETTLED straights - corner exits feed a
    # legitimate ~L*kappa heading term that decays over ~5 m (Stanley's
    # lateral pole), so corners are dilated by 8 m before measuring
    curv_at = np.abs(PATH.curvature_rad_m[
        (circ.s_m / PATH.arc_step_m).astype(int) % PATH.n_samples])
    corner = curv_at > 0.2
    dilated = corner.copy()
    for sh in range(-160, 161):              # +/- 8 m of corner allowance
        dilated |= np.roll(corner, sh)
    straight = mask & ~dilated
    rms_psi = float(np.degrees(np.std(circ.psi_e_rad[straight]))) \
        if int(np.sum(straight)) >= 50 else float("nan")
    rep.check("S02", "heading error tight on settled straights",
              rms_psi == rms_psi and rms_psi <= 1.0
              and int(np.sum(straight)) >= 200,
              f"settled-straight RMS {rms_psi:.2f} deg over "
              f"{int(np.sum(straight))} samples (lim 1.0)")
    rep.metric("circuit_straight_heading_rms_deg", rms_psi)
    rep.metric("circuit_heading_max_deg",
               float(np.degrees(np.max(np.abs(circ.psi_e_rad[mask])))))

    # S04: the tight corner
    tight = mask & (np.abs(PATH.curvature_rad_m[
        (circ.s_m / PATH.arc_step_m).astype(int) % PATH.n_samples]) > 0.3)
    tight_max = float(np.max(np.abs(circ.e_ct_m[tight]))) \
        if int(np.sum(tight)) >= 20 else float("nan")
    rep.check("S04", "tight corner tracked (curvature feedthrough)",
              tight_max == tight_max and tight_max <= 0.05,
              f"max |e_ct| {tight_max * 1e3:.2f} mm inside the "
              f"{1.0 / max_curv:.1f} m radius corner (lim 50 mm)")
    rep.metric("circuit_tight_corner_max_e_ct_m", tight_max)

    # ================================================== 4 actuators & edges
    rep.section("Actuator limits and edge cases")
    rate = np.abs(np.diff(np.degrees(circ.delta_rad))) / PLANT_CFG.dt_s
    kick = run_kick(PATH, KICK_AT_M, KICK_SIZE_M, PLANT_CFG, CTRL_CFG,
                    PATH_CFG)
    rate_k = np.abs(np.diff(np.degrees(kick.delta_rad))) / PLANT_CFG.dt_s
    rate_max = float(max(rate.max(), rate_k.max()))
    ang_max = float(max(np.max(np.abs(circ.delta_rad)),
                        np.max(np.abs(kick.delta_rad))))
    rep.check("E03", "steer angle + rate limits respected (circuit + kick)",
              ang_max <= PLANT_CFG.steer_angle_max_rad + 1e-9
              and rate_max <= math.degrees(PLANT_CFG.steer_rate_max_rad_s) * 1.02,
              f"max |delta| {math.degrees(ang_max):.1f} deg "
              f"(lim {math.degrees(PLANT_CFG.steer_angle_max_rad):.0f}), "
              f"max rate {rate_max:.0f} deg/s (lim "
              f"{math.degrees(PLANT_CFG.steer_rate_max_rad_s):.0f})")
    rep.metric("steer_angle_max_used_deg", math.degrees(ang_max))
    rep.metric("steer_rate_max_used_deg_s", rate_max)

    # E04: kick recovery
    i_kick = int(kick.n * KICK_AT_M / max(kick.distance_m, 1e-9))
    d_rec = _convergence_travel_from(kick, i_kick, CONV_THRESH_M) - KICK_AT_M
    rep.check("E04", "0.5 m slip kick recovers",
              d_rec <= REC_DIST_M,
              f"back under {CONV_THRESH_M * 1e3:.0f} mm {d_rec:.1f} m after "
              f"the kick (lim {REC_DIST_M:.0f} m); peak after kick "
              f"{float(np.max(np.abs(kick.e_ct_m[i_kick:]))) * 1e3:.0f} mm")
    rep.metric("kick_recovery_m", d_rec)

    # E02: creep command bounded by k_soft
    ctrl = StanleyController(PATH, PLANT_CFG.wheelbase_m, CTRL_CFG)
    tr0 = PathTracker(PATH, PATH_CFG)
    tr0.last_idx = 200
    ctrl.tracker = tr0
    fx, fy = 18.07, 10.0                    # on the right straight
    psi0 = math.pi / 2.0
    dx, dy = -math.sin(psi0) * CREEP_E, math.cos(psi0) * CREEP_E  # 1 m left
    d_creep, e_creep, _pe, _i = ctrl.command(fx + dx, fy + dy, psi0, CREEP_V)
    expect = math.atan2(CTRL_CFG.k_gain * CREEP_E, CTRL_CFG.k_soft_m_s)
    rep.check("E02", "creep command bounded by k_soft (no 90 deg slam)",
              abs(d_creep) <= math.radians(CREEP_DELTA_MAX_DEG)
              and math.isfinite(d_creep),
              f"v=0, e=1 m: delta {math.degrees(d_creep):.1f} deg, "
              f"cross-track term {math.degrees(expect):.1f} deg "
              f"(lim {CREEP_DELTA_MAX_DEG:.0f})")
    rep.metric("creep_delta_deg", math.degrees(d_creep))

    # V01: invalid configurations must raise
    rejects, total_cases = 0, 8
    for bad in (lambda: VehicleConfig(wheelbase_m=0.0),
                lambda: VehicleConfig(tau_drive_s=0.0),
                lambda: VehicleConfig(steer_angle_max_rad=2.0),
                lambda: VehicleConfig(dt_s=-1.0),
                lambda: StanleyConfig(k_gain=0.0),
                lambda: StanleyConfig(k_soft_m_s=-1.0),
                lambda: PathConfig(arc_step_m=0.0),
                lambda: build_warehouse_path(
                    waypoints=np.zeros((3, 2)))):
        try:
            bad()
        except ValueError:
            rejects += 1
        except Exception:
            pass
    rep.check("V01", "invalid configurations rejected",
              rejects == total_cases, f"{rejects}/{total_cases} raised ValueError")

    # ================================================== figures
    if make_plots:
        offsets = (+0.25, -0.25, +0.5, -0.5, +1.0, -1.0)
        env = {o: run_offset_start(PATH, o, PLANT_CFG, CTRL_CFG, PATH_CFG,
                                   cruise_m_s=V_CRUISE) for o in offsets}
        _make_figures(img_dir, circ, kick, conv, env)

    failed = [cid for cid, ok in rep.results if not ok]
    print(f"\n{len(rep.results) - len(failed)}/{len(rep.results)} checks passed")
    if failed:
        print("FAILING: " + ", ".join(failed))
        return rep.results, rep.metrics, False
    return rep.results, rep.metrics, True


def _convergence_travel_from(res: RunResult, start_idx: int, thresh_m: float):
    """Distance after start_idx until |e_ct| last touches the threshold."""
    e = np.abs(res.e_ct_m[start_idx:])
    above = np.where(e >= thresh_m)[0]
    if above.size == 0:
        return 0.0
    frac = (start_idx + above[-1] + 1) / res.n
    return float(res.distance_m * frac)


def _make_figures(img_dir, circ, kick, conv, env):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 1: route + trace
    fig, ax = plt.subplots(figsize=(9, 8))
    ax.plot(PATH.x_m, PATH.y_m, "k--", lw=1.0, label="mapped path")
    ax.plot(circ.x_m, circ.y_m, "tab:blue", lw=1.2, label="AGV trace")
    wp_step = max(1, PATH.n_samples // 40)
    ax.quiver(PATH.x_m[::wp_step], PATH.y_m[::wp_step],
              PATH.tx[::wp_step], PATH.ty[::wp_step],
              angles="xy", scale_units="xy", scale=8, width=0.003,
              alpha=0.5, color="gray")
    ax.set_aspect("equal")
    ax.set_xlabel("x, m")
    ax.set_ylabel("y, m")
    ax.set_title(f"Warehouse circuit {PATH.total_length_m:.0f} m: mapped path vs AGV trace")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "warehouse_route.png", dpi=130)
    plt.close(fig)

    # 2: errors vs arc position
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    ax1.plot(circ.s_m, circ.e_ct_m * 1e3, lw=0.8)
    ax1.axhline(20, color="r", ls=":", lw=0.8)
    ax1.axhline(-20, color="r", ls=":", lw=0.8)
    ax1.set_ylabel("cross-track error, mm")
    ax1.grid(alpha=0.3)
    ax2.plot(circ.s_m, np.degrees(circ.psi_e_rad), lw=0.8)
    ax2.set_xlabel("nearest-point arc position s, m")
    ax2.set_ylabel("heading error, deg")
    ax2.grid(alpha=0.3)
    fig.suptitle("Full circuit: cross-track and heading error (laps start at s=0)")
    fig.tight_layout()
    fig.savefig(img_dir / "errors_vs_arclength.png", dpi=130)
    plt.close(fig)

    # 3: steering profile on the circuit
    fig, ax = plt.subplots(figsize=(10, 4.2))
    t = circ.t_s
    ax.plot(t, np.degrees(circ.delta_cmd_rad), "tab:orange", lw=0.8,
            label="command")
    ax.plot(t, np.degrees(circ.delta_rad), "tab:blue", lw=1.0, label="achieved")
    ax.axhline(math.degrees(PLANT_CFG.steer_angle_max_rad), color="r",
               ls=":", lw=0.8, label="limits")
    ax.axhline(-math.degrees(PLANT_CFG.steer_angle_max_rad), color="r",
               ls=":", lw=0.8)
    ax.set_xlabel("time, s")
    ax.set_ylabel("steering angle, deg")
    ax.set_title("Steering profile over the full circuit")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "steering_profile.png", dpi=130)
    plt.close(fig)

    # 4: convergence envelope from six offsets
    fig, ax = plt.subplots(figsize=(10, 4.2))
    for off, res in env.items():
        ax.plot(res.distance_m * np.arange(res.n) / res.n,
                res.e_ct_m * 1e3, lw=1.0, label=f"{off:+.2f} m")
    ax.axhline(20, color="r", ls=":", lw=0.8)
    ax.axhline(-20, color="r", ls=":", lw=0.8)
    ax.set_xlabel("distance travelled, m")
    ax.set_ylabel("cross-track error, mm")
    ax.set_title("Convergence envelope: six initial offsets, 2 m/s")
    ax.legend(ncol=3, fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "convergence_envelope.png", dpi=130)
    plt.close(fig)

    # 5: corner detail (tightest curvature region)
    ic = int(np.argmax(np.abs(PATH.curvature_rad_m)))
    lo, hi = max(0, ic - 200), min(PATH.n_samples, ic + 200)
    fig, ax = plt.subplots(figsize=(8, 8))
    ax.plot(PATH.x_m[lo:hi], PATH.y_m[lo:hi], "k--", lw=1.2, label="mapped path")
    m = (circ.s_m / PATH.arc_step_m).astype(int) % PATH.n_samples
    sel = (m >= lo) & (m < hi)
    ax.plot(circ.x_m[sel], circ.y_m[sel], "tab:blue", lw=1.4, label="AGV trace")
    ax.set_aspect("equal")
    ax.set_xlabel("x, m")
    ax.set_ylabel("y, m")
    ax.set_title(f"Tight corner detail (radius {1.0 / np.max(np.abs(PATH.curvature_rad_m)):.2f} m): "
                 f"max |e| {np.max(np.abs(circ.e_ct_m[sel])) * 1e3:.1f} mm")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "corner_detail.png", dpi=130)
    plt.close(fig)


def main():
    _, _, ok = run_checks(make_plots=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
