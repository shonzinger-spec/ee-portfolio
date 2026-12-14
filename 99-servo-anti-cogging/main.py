"""Servo motor anti-cogging feed-forward calibration - validation script.

Builds the calibration map on the simulated axis, exercises the runtime
feed-forward lookup, and prints one PASS/FAIL line per check with METRIC
lines for every number the README quotes. Figures land in docs/img/.

    python3 main.py

Everything is simulation: no motor, drive, encoder or transducer exists,
and nothing here is a claim about a real product or certification.
"""

from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from servo_cogging import (  # noqa: E402
    CalibrationConfig,
    CompensationMap,
    DriveConfig,
    MechanicalPlant,
    PlantConfig,
    VelocityServo,
    ac_rms,
    angle_harmonics,
    cogging_torque,
    dissipated_power,
    fold_and_bin,
    interpolate_map,
    run_calibration,
    steady_sweep,
    trapezoid_velocity,
)

# --------------------------------------------------------------------------
# frozen configuration (the design constants the mutants are measured against)
# --------------------------------------------------------------------------
PLANT = PlantConfig()
DRIVE = DriveConfig()
CAL = CalibrationConfig()

SWEEP_OMEGA_RAD_S = 2.0 * math.pi      # 60 rpm = 1 mech rev/s -> 60 Hz cogging
SWEEP_DURATION_S = 3.0
SWEEP_SETTLE_S = 1.0                   # analysis window = revs 2..3 (integer)

MOVE_V_MAX_RAD_S = 20.0
MOVE_ACCEL_RAD_S2 = 300.0
MOVE_DURATION_S = 1.0

STEP_OMEGA_RAD_S = 100.0               # E03 saturation stress step
STEP_DURATION_S = 0.5
OVERSHOOT_LIMIT_RAD_S = 10.0           # anti-windup keeps it near 8

MAX_ORDER = 400                        # harmonic search order per rev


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
    m = PLANT.cogging_periods_per_rev
    print("Configuration")
    print(f"  plant: J {PLANT.inertia_kg_m2 * 1e3:.1f} mkg*m^2, viscous b "
          f"{PLANT.viscous_nms_per_rad * 1e3:.3f} mN*m*s/rad, Coulomb "
          f"{PLANT.coulomb_nm * 1e3:.1f} mN*m, torque limit "
          f"+/-{PLANT.torque_limit_nm:.2f} N*m")
    print(f"  cogging truth: {PLANT.slots}-slot {PLANT.poles}-pole PMSM, "
          f"LCM {m} periods/rev, harmonics {PLANT.harmonic_orders}/rev, "
          f"amplitudes "
          f"{', '.join(f'{a * 1e3:.1f}' for a in PLANT.harmonic_amplitudes_nm)} mN*m, "
          f"RMS {PLANT.cogging_rms_nm * 1e3:.2f} mN*m")
    print(f"  encoder: {PLANT.encoder_counts_per_rev}-count absolute "
          f"(20-bit), velocity feedback 2 ms finite difference "
          f"(LSB {2 * math.pi / PLANT.encoder_counts_per_rev / DRIVE.velocity_window_s * 1e3:.2f} mrad/s)")
    print(f"  drive: 10 kHz, Kp {DRIVE.kp_nm_s_per_rad:.3f} N*m/(rad/s), "
          f"Ki {DRIVE.ki_nm_per_rad:.1f} N*m/rad, integral clamp "
          f"{DRIVE.integral_limit_nm:.2f} N*m, conditional anti-windup")
    print(f"  calibration: {CAL.n_bins} bins (0.25 deg), {CAL.omega_cal_rad_s:.1f} rad/s "
          f"drag, {CAL.revolutions_per_direction} revs/direction "
          f"({CAL.skip_revolutions} skipped), {CAL.passes} learning passes, "
          f"2 kHz, transducer sigma {CAL.sigma_measurement_nm * 1e3:.1f} mN*m, "
          f"seed {CAL.seed}")
    print(f"  scenarios: sweep {SWEEP_OMEGA_RAD_S / (2 * math.pi) * 60:.0f} rpm for "
          f"{SWEEP_DURATION_S:.0f} s; move {MOVE_V_MAX_RAD_S:.0f} rad/s at "
          f"{MOVE_ACCEL_RAD_S2:.0f} rad/s^2; step {STEP_OMEGA_RAD_S:.0f} rad/s")
    print("  seeds: calibration noise 9900 only; all other results deterministic")


def _calibrate(**overrides):
    """Calibration with the frozen config, possibly overridden."""
    cal = replace(CAL, **overrides) if overrides else CAL
    return run_calibration(
        PLANT, DRIVE, cal,
        cogging_truth_fn=lambda th: cogging_torque(PLANT, th))


def _harmonic_errors(res: CalibrationResult):
    """Recovered-vs-truth amplitudes for the modelled cogging harmonics.

    Projected on the map's own uniform grid (1440 points, Nyquist 720 -
    far above the order-240 learning band, so no aliasing).
    """
    est = angle_harmonics(res.map.theta_centers_rad, -res.map.values_nm,
                          360, n_bins=res.map.n_bins)
    truth_orders = np.asarray(PLANT.harmonic_orders)
    truth_amps = np.asarray(PLANT.harmonic_amplitudes_nm)
    measured = est[truth_orders - 1]
    return measured, truth_amps, est


def run_checks(make_plots=True):
    rep = Report()
    print("Servo anti-cogging feed-forward calibration 99 - main.py "
          "(synthetic axis; simulation only, no hardware, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ================================================== 1 plant model
    rep.section("Plant model (cogging + friction + energy)")

    # P01: cogging spectrum on a fine grid matches the pinned harmonic table
    theta_fine = np.linspace(0.0, 2 * math.pi, 8192, endpoint=False)
    t_cog = cogging_torque(PLANT, theta_fine)
    spec = angle_harmonics(theta_fine, t_cog, MAX_ORDER, n_bins=8192)
    truth_orders = np.asarray(PLANT.harmonic_orders)
    truth_amps = np.asarray(PLANT.harmonic_amplitudes_nm)
    measured = spec[truth_orders - 1]
    worst_line = np.max(np.abs(measured - truth_amps))
    spurious = spec.copy()
    spurious[truth_orders - 1] = 0.0
    worst_spurious = float(np.max(spurious))
    rep.check("P01", "cogging spectrum matches pinned harmonics",
              worst_line <= 1e-9 and worst_spurious <= 1e-9,
              f"worst line err {worst_line * 1e3:.2e} mN*m, worst spurious "
              f"{worst_spurious * 1e3:.2e} mN*m (lim 1e-6 mN*m each)")
    rep.metric("cogging_harmonic_worst_err_nm", worst_line)

    # P02: friction law - mean drag torque at 2 rad/s (tanh term == 1),
    # analysed over exactly one full revolution so cogging averages to zero
    servo = VelocityServo(PLANT, DRIVE, map_=None, feedforward=False)
    ref = steady_sweep(2.0, 2.0, DRIVE.ts_s)
    rec = servo.run(ref)
    i0 = int(0.5 / DRIVE.ts_s)
    i1 = int(1.5 / DRIVE.ts_s)                 # 1.0 s at 2 rad/s = 1 rev
    t_drag = rec["torque_cmd_nm"][i0:i1]
    th_drag = rec["theta_rad"][i0:i1]
    _, drag_by_angle, _ = fold_and_bin(th_drag, t_drag, 720)
    mean_drag = float(np.nanmean(drag_by_angle))
    expect = PLANT.viscous_nms_per_rad * 2.0 + PLANT.coulomb_nm
    rep.check("P02", "CW drag torque = b*w + T_c at 2 rad/s",
              abs(mean_drag - expect) <= 0.3e-3,
              f"measured {mean_drag * 1e3:.3f} mN*m vs law "
              f"{expect * 1e3:.3f} mN*m (tol 0.3)")
    rep.metric("drag_mean_nm", mean_drag)

    # P03: free spin-down conserves energy minus friction exactly
    plant = MechanicalPlant(PLANT, theta0_rad=0.3, omega0_rad_s=5.0)
    ts = 1.0e-4
    n = int(1.0 / ts)
    e0 = plant.kinetic_energy_j() + plant.potential_energy_j()
    diss = 0.0
    prev_w = plant.omega
    w_trace = []
    for _ in range(n):
        plant.step(0.0, ts)
        w_trace.append(plant.omega)
    w_trace = np.array(w_trace)
    w_mid = 0.5 * (w_trace[:-1] + w_trace[1:])
    e1 = plant.kinetic_energy_j() + plant.potential_energy_j()
    diss = float(np.sum(dissipated_power(PLANT, w_mid)) * ts)
    balance = abs((e1 - e0) + diss)
    rep.check("P03", "spin-down: dE + integral(P_diss) = 0",
              balance <= 1e-3 * diss,
              f"|dE+P_diss| {balance:.3e} J vs dissipated {diss:.3e} J "
              f"(tol 0.1%)")
    rep.metric("spindown_energy_err_j", balance)

    # ================================================== 2 calibration
    rep.section(f"Calibration cycle (bidirectional drag, {CAL.n_bins} bins, "
                f"{CAL.passes} passes)")
    res = _calibrate()

    measured, truth_amps, full_spec = _harmonic_errors(res)
    harm_err = float(np.max(np.abs(measured - truth_amps)))
    rep.check("C01", "map recovers cogging harmonic amplitudes",
              harm_err <= 0.35e-3 and res.bin_residual_rms_nm <= 0.30e-3,
              f"worst |A_hat-A| {harm_err * 1e3:.4f} mN*m (lim 0.35), bin "
              f"residual RMS {res.bin_residual_rms_nm * 1e3:.4f} mN*m "
              f"(lim 0.30; a 1-pass cal sits at ~1.1)")
    rep.metric("map_harmonic_worst_err_nm", harm_err)
    rep.metric("map_bin_residual_rms_nm", res.bin_residual_rms_nm)
    for k, (o, a, m_) in enumerate(zip(truth_orders, truth_amps, measured)):
        rep.metric(f"map_harmonic_{o}_nm", m_)
        rep.metric(f"cogging_truth_{o}_nm", a)

    rep.check("C02", "direction pairing cancels Coulomb + viscous DC",
              abs(res.dc_residual_nm) <= 0.02e-3,
              f"map DC {res.dc_residual_nm * 1e3:.4f} mN*m (lim 0.02)")
    rep.metric("map_dc_residual_nm", res.dc_residual_nm)

    map_rms = float(np.sqrt(np.mean(res.map.values_nm ** 2)))
    rms_err = abs(map_rms - PLANT.cogging_rms_nm) / PLANT.cogging_rms_nm
    rep.check("C03", "map RMS matches theoretical cogging RMS",
              rms_err <= 0.02,
              f"map {map_rms * 1e3:.3f} mN*m vs theory "
              f"{PLANT.cogging_rms_nm * 1e3:.3f} mN*m (tol 2%)")
    rep.metric("map_rms_nm", map_rms)
    rep.metric("cogging_rms_theory_nm", PLANT.cogging_rms_nm)

    rep.check("C04", "every bin well-visited in both directions",
              res.min_visits >= 300,
              f"min visits {res.min_visits} over "
              f"{res.wall_revolutions:.0f} revs dragged (lim 300)")
    rep.metric("calibration_min_visits", res.min_visits)

    # ================================================== 3 runtime feed-forward
    rep.section("Runtime feed-forward (steady 60 rpm sweep)")

    servo_off = VelocityServo(PLANT, DRIVE, map_=res.map, feedforward=False)
    servo_on = VelocityServo(PLANT, DRIVE, map_=res.map, feedforward=True)
    ref = steady_sweep(SWEEP_OMEGA_RAD_S, SWEEP_DURATION_S, DRIVE.ts_s)
    rec_off = servo_off.run(ref)
    rec_on = servo_on.run(ref)
    i0 = int(SWEEP_SETTLE_S / DRIVE.ts_s)
    win = slice(i0, None)                      # revs 2..3, integer revs

    vel_rip_off = ac_rms(rec_off["omega_rad_s"][win] - SWEEP_OMEGA_RAD_S)
    vel_rip_on = ac_rms(rec_on["omega_rad_s"][win] - SWEEP_OMEGA_RAD_S)
    vel_factor = vel_rip_off / vel_rip_on
    rep.check("R01", "velocity ripple crushed by feed-forward",
              vel_factor >= 5.0,
              f"ripple {vel_rip_off * 1e3:.2f} -> {vel_rip_on * 1e3:.3f} "
              f"mrad/s ({vel_factor:.1f}x, lim 5x)")
    rep.metric("velocity_ripple_off_rad_s", vel_rip_off)
    rep.metric("velocity_ripple_on_rad_s", vel_rip_on)
    rep.metric("velocity_ripple_factor", vel_factor)

    # R02: the LOOP's torque burden (PI part = command minus feed-forward).
    # The TOTAL command always contains the physical cogging - feed-forward
    # moves the ripple out of the loop, it cannot delete the torque.
    tq_rip_off = ac_rms(rec_off["torque_pi_nm"][win])
    tq_rip_on = ac_rms(rec_on["torque_pi_nm"][win])
    tq_factor = tq_rip_off / tq_rip_on
    rep.check("R02", "velocity-loop torque burden crushed by FF",
              tq_factor >= 5.0 and tq_rip_on <= 1.0e-3,
              f"PI-part ripple {tq_rip_off * 1e3:.2f} -> {tq_rip_on * 1e3:.3f} "
              f"mN*m ({tq_factor:.1f}x, lim 5x and 1.0 mN*m)")
    rep.metric("torque_pi_ripple_off_nm", tq_rip_off)
    rep.metric("torque_pi_ripple_on_nm", tq_rip_on)
    rep.metric("torque_pi_ripple_factor", tq_factor)
    rep.metric("torque_total_ripple_on_nm",
               ac_rms(rec_on["torque_cmd_nm"][win]))

    # R03: trapezoidal move - position ripple shrinks on the CRUISE segment.
    # (The accel/decel segments are dominated by the velocity loop's finite
    # stiffness - J*a/Ki ~ 53 mrad of integrator lag that feed-forward does
    # not touch - so the honest cogging metric is the constant-speed cruise.)
    ts = DRIVE.ts_s
    t_grid = np.arange(int(MOVE_DURATION_S / ts)) * ts
    v_ref, th_ref = trapezoid_velocity(
        t_grid, MOVE_V_MAX_RAD_S, MOVE_ACCEL_RAD_S2)
    rec_mv_off = VelocityServo(PLANT, DRIVE, map_=res.map,
                               feedforward=False).run(v_ref)
    rec_mv_on = VelocityServo(PLANT, DRIVE, map_=res.map,
                              feedforward=True).run(v_ref)
    t_acc = MOVE_V_MAX_RAD_S / MOVE_ACCEL_RAD_S2
    cruise = slice(int((t_acc + 0.05) / ts), int((MOVE_DURATION_S - t_acc - 0.05) / ts))
    pos_err_off = rec_mv_off["theta_rad"][cruise] - th_ref[cruise]
    pos_err_on = rec_mv_on["theta_rad"][cruise] - th_ref[cruise]
    # unwrap around the 2*pi boundary (the move crosses it ~3 times)
    pos_err_off = (pos_err_off + math.pi) % (2 * math.pi) - math.pi
    pos_err_on = (pos_err_on + math.pi) % (2 * math.pi) - math.pi
    # the position record also carries the quantized-velocity limit cycle
    # (order ~2600/rev at 20 rad/s, feed-forward cannot touch it) - the
    # cogging metric is the ripple AT THE COGGING ORDERS
    pe_h_off = angle_harmonics(rec_mv_off["theta_rad"][cruise], pos_err_off,
                               360, n_bins=4096)
    pe_h_on = angle_harmonics(rec_mv_on["theta_rad"][cruise], pos_err_on,
                              360, n_bins=4096)
    cog_idx = np.asarray(PLANT.harmonic_orders) - 1
    pe_off = float(np.max(pe_h_off[cog_idx]))
    pe_on = float(np.max(pe_h_on[cog_idx]))
    pe_factor = pe_off / pe_on
    rep.check("R03", "cruise position ripple at cogging orders shrinks",
              pe_factor >= 2.0,
              f"worst order amplitude {pe_off * 1e6:.2f} -> {pe_on * 1e6:.3f} "
              f"urad ({pe_factor:.1f}x, lim 2x)")
    rep.metric("move_pos_cog_ripple_off_rad", pe_off)
    rep.metric("move_pos_cog_ripple_on_rad", pe_on)
    rep.metric("move_pos_cog_factor", pe_factor)
    rep.metric("move_pos_total_rms_on_rad", ac_rms(pos_err_on))

    # ================================================== 4 interpolator & edges
    rep.section("Interpolator and edge cases")

    # E01: interpolation exactness + wraparound continuity
    known = lambda th: (1.7e-3 * np.sin(3 * th) + 0.9e-3 * np.cos(7 * th))
    test_map = CompensationMap(
        n_bins=720, values_nm=known((np.arange(720) + 0.5) * 2 * math.pi / 720))
    grid = np.linspace(0.0, 2 * math.pi, 100000, endpoint=False)
    err = np.abs(interpolate_map(test_map, grid) - known(grid))
    # linear-interp bound: |f''|_max * w^2 / 8
    w = test_map.bin_width_rad
    bound = (1.7e-3 * 9 + 0.9e-3 * 49) * w * w / 8
    wrap_jump = abs(float(interpolate_map(test_map, np.array([2 * math.pi - 1e-9]))[0])
                    - float(interpolate_map(test_map, np.array([1e-9]))[0]))
    center_err = float(np.max(np.abs(
        interpolate_map(test_map, test_map.theta_centers_rad) - test_map.values_nm)))
    rep.check("E01", "interpolator exact at centres, bounded + continuous",
              center_err <= 1e-12 and np.max(err) <= bound + 1e-12
              and wrap_jump <= 1e-9,
              f"centre err {center_err:.1e} (lim 1e-12), max dev "
              f"{np.max(err) * 1e3:.4f} mN*m (bound {bound * 1e3:.4f}), "
              f"wrap jump {wrap_jump:.1e}")
    rep.metric("interp_max_dev_nm", float(np.max(err)))
    rep.metric("interp_bound_nm", bound)

    # E02: feed-forward disabled == no map at all (bit-identical)
    a = VelocityServo(PLANT, DRIVE, map_=res.map, feedforward=False).run(ref[:5000])
    b = VelocityServo(PLANT, DRIVE, map_=None, feedforward=False).run(ref[:5000])
    identical = all(np.array_equal(a[k], b[k]) for k in a)
    rep.check("E02", "FF-disabled drive identical to map-free drive",
              identical, "torque/velocity arrays bit-identical (5000 steps)")

    # E03: saturation + anti-windup on a violent velocity step
    rec_step_on = VelocityServo(PLANT, DRIVE, map_=res.map,
                                feedforward=True).run(
        steady_sweep(STEP_OMEGA_RAD_S, STEP_DURATION_S, DRIVE.ts_s))
    omega_peak = float(np.max(rec_step_on["omega_rad_s"]))
    overshoot = omega_peak - STEP_OMEGA_RAD_S
    sat_any = bool(np.any(rec_step_on["saturated"]))
    limit_ok = float(np.max(np.abs(rec_step_on["torque_cmd_nm"]))) <= \
        PLANT.torque_limit_nm + 1e-12
    rep.check("E03", "torque ceiling respected, no integrator windup",
              sat_any and limit_ok and overshoot <= OVERSHOOT_LIMIT_RAD_S,
              f"overshoot {overshoot:.2f} rad/s (lim {OVERSHOOT_LIMIT_RAD_S}), "
              f"peak |T| {np.max(np.abs(rec_step_on['torque_cmd_nm'])):.3f} "
              f"N*m (lim {PLANT.torque_limit_nm}), saturating: {sat_any}")
    rep.metric("step_overshoot_rad_s", overshoot)

    # E04: single-revolution single-pass quick calibration - the fast
    # commissioning path - is coarse (loop residue ~1 mN*m) but bounded
    res_1rev = _calibrate(revolutions_per_direction=1, skip_revolutions=0,
                          passes=1)
    m1, _, _ = _harmonic_errors(res_1rev)
    fast_err = float(np.max(np.abs(m1 - truth_amps)))
    rep.check("E04", "1-rev 1-pass quick cal bounded (coarse but usable)",
              fast_err <= 1.5e-3,
              f"worst |A_hat-A| {fast_err * 1e3:.4f} mN*m (lim 1.5) vs "
              f"{CAL.revolutions_per_direction}-rev 2-pass 0.35 limit")
    rep.metric("quickcal_harmonic_worst_err_nm", fast_err)

    # V01: invalid configurations must raise, not silently proceed
    rejects = 0
    total_cases = 8
    try:
        PlantConfig(inertia_kg_m2=0.0)
    except ValueError:
        rejects += 1
    try:
        PlantConfig(harmonic_amplitudes_nm=(1e-3,), harmonic_phases_rad=(0.0, 0.5))
    except ValueError:
        rejects += 1
    try:
        DriveConfig(ts_s=-1.0)
    except ValueError:
        rejects += 1
    try:
        DriveConfig(velocity_window_s=1e-5)  # < ts_s=1e-4
    except ValueError:
        rejects += 1
    try:
        CalibrationConfig(omega_cal_rad_s=0.0)
    except ValueError:
        rejects += 1
    try:
        CalibrationConfig(skip_revolutions=5, revolutions_per_direction=4)
    except ValueError:
        rejects += 1
    bad = CompensationMap(n_bins=720,
                          values_nm=np.full(720, np.nan))
    try:
        bad.validate(PLANT)
    except ValueError:
        rejects += 1
    wrong_len = CompensationMap(n_bins=720, values_nm=np.zeros(719))
    try:
        wrong_len.validate(PLANT)
    except ValueError:
        rejects += 1
    rep.check("V01", "invalid configurations rejected",
              rejects == total_cases, f"{rejects}/{total_cases} raised ValueError")

    # ================================================== figures
    if make_plots:
        _, th_ref_full = trapezoid_velocity(
            t_grid, MOVE_V_MAX_RAD_S, MOVE_ACCEL_RAD_S2)
        _make_figures(img_dir, res, rec_off, rec_on, win,
                      rec_mv_off, rec_mv_on, v_ref, th_ref_full, t_grid)

    failed = [cid for cid, ok in rep.results if not ok]
    print(f"\n{len(rep.results) - len(failed)}/{len(rep.results)} checks passed")
    if failed:
        print("FAILING: " + ", ".join(failed))
        return rep.results, rep.metrics, False
    return rep.results, rep.metrics, True


def _make_figures(img_dir, res, rec_off, rec_on, win, rec_mv_off,
                  rec_mv_on, v_ref, th_ref, t_grid):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    m = PLANT.cogging_periods_per_rev

    # 1: cogging profile vs calibrated map
    fig, ax = plt.subplots(figsize=(10, 5))
    th_fine = np.linspace(0, 2 * math.pi, 4000)
    ax.plot(np.degrees(th_fine), cogging_torque(PLANT, th_fine) * 1e3,
            "k-", lw=1.2, label="cogging truth")
    ax.plot(np.degrees(res.map.theta_centers_rad), -res.map.values_nm * 1e3,
            "r.", ms=2.5, label="recovered (map, sign-corrected)")
    ax.set_xlabel("shaft angle, deg")
    ax.set_ylabel("cogging torque, mN*m")
    ax.set_title(f"Cogging torque vs calibrated map ({m} periods/rev)")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "cogging_profile.png", dpi=130)
    plt.close(fig)

    # 2: loop-burden (PI-part) ripple spectrum before/after
    fig, ax = plt.subplots(figsize=(10, 5))
    orders = np.arange(1, 361)
    sp_off = angle_harmonics(rec_off["theta_rad"][win],
                             rec_off["torque_pi_nm"][win], 360, n_bins=8192)
    sp_on = angle_harmonics(rec_on["theta_rad"][win],
                            rec_on["torque_pi_nm"][win], 360, n_bins=8192)
    ax.bar(orders, sp_off * 1e3, width=1.4, color="tab:red", alpha=0.6,
           label="FF off")
    ax.bar(orders, sp_on * 1e3, width=1.4, color="tab:green", alpha=0.8,
           label="FF on (loop burden)")
    for o in PLANT.harmonic_orders:
        ax.axvline(o, color="k", ls=":", lw=0.8)
    ax.set_yscale("log")
    ax.set_xlabel("harmonic order, per mechanical rev")
    ax.set_ylabel("velocity-loop output ripple, mN*m")
    ax.set_title("Loop torque burden at 60 rpm: before vs after feed-forward")
    ax.legend()
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "ripple_spectrum.png", dpi=130)
    plt.close(fig)

    # 3: velocity error trace
    fig, ax = plt.subplots(figsize=(10, 4.2))
    n_show = int(0.15 / DRIVE.ts_s)
    i0 = int(SWEEP_SETTLE_S / DRIVE.ts_s)
    t_axis = np.arange(n_show) * DRIVE.ts_s * 1e3
    ax.plot(t_axis, (rec_off["omega_rad_s"][i0:i0 + n_show]
                     - SWEEP_OMEGA_RAD_S) * 1e3, "tab:red", lw=0.9,
            label="FF off")
    ax.plot(t_axis, (rec_on["omega_rad_s"][i0:i0 + n_show]
                     - SWEEP_OMEGA_RAD_S) * 1e3, "tab:green", lw=0.9,
            label="FF on")
    ax.set_xlabel("time, ms")
    ax.set_ylabel("velocity error, mrad/s")
    ax.set_title("Velocity ripple at 60 rpm (window 150 ms = 9 cogging periods)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "velocity_ripple.png", dpi=130)
    plt.close(fig)

    # 4: tracking demo
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True)
    ax1.plot(t_grid, v_ref, "k-", label="reference")
    ax1.plot(t_grid, rec_mv_off["omega_rad_s"], "tab:red", lw=0.8, label="FF off")
    ax1.plot(t_grid, rec_mv_on["omega_rad_s"], "tab:green", lw=0.8, label="FF on")
    ax1.set_ylabel("velocity, rad/s")
    ax1.legend(loc="lower right")
    ax1.grid(alpha=0.3)
    ax1.set_title("Trapezoidal move (20 rad/s, 300 rad/s^2)")
    pe_off = (rec_mv_off["theta_rad"] - th_ref)
    pe_on = (rec_mv_on["theta_rad"] - th_ref)
    pe_off = (pe_off + math.pi) % (2 * math.pi) - math.pi
    pe_on = (pe_on + math.pi) % (2 * math.pi) - math.pi
    ax2.plot(t_grid, pe_off * 1e6, "tab:red", lw=0.8)
    ax2.plot(t_grid, pe_on * 1e6, "tab:green", lw=0.8)
    ax2.set_xlabel("time, s")
    ax2.set_ylabel("position error, urad")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "tracking_demo.png", dpi=130)
    plt.close(fig)

    # 5: calibration convergence - averaging (1 pass) then learning (2nd pass)
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    revs_list = [1, 2, 4, 8, 16]
    errs = []
    for r in revs_list:
        rr = _calibrate(revolutions_per_direction=r, skip_revolutions=0,
                        passes=1)
        errs.append(rr.bin_residual_rms_nm * 1e3)
    ax.plot(revs_list, errs, "o-", label="1 pass (averaging only)")
    ax.axhline(res.bin_residual_rms_nm * 1e3, color="tab:green", ls="--",
               lw=1.2, label=f"2 passes, {CAL.revolutions_per_direction} revs "
                             f"({res.bin_residual_rms_nm * 1e3:.2f} mN*m)")
    ax.axhline(0.30, color="k", ls=":", lw=1.0)
    ax.text(CAL.revolutions_per_direction, 0.31, "C01 limit 0.30 mN*m",
            ha="right", va="bottom", fontsize=8)
    ax.set_xscale("log", base=2)
    ax.set_xlabel("revolutions averaged per direction (1-pass points)")
    ax.set_ylabel("map bin residual RMS, mN*m")
    ax.set_title("Calibration convergence: averaging then iterative learning")
    ax.legend()
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "calibration_convergence.png", dpi=130)
    plt.close(fig)


def main():
    _, _, ok = run_checks(make_plots=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
