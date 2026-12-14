"""Anti-cogging calibration: slow bidirectional drag + iterative learning.

Method (the standard industrial anti-cogging calibration cycle, with the
two refinements this study needs):

1. The velocity servo (feed-forward disabled) drags the axis at a slow
   constant speed omega_cal, first clockwise (increasing theta), then
   counter-clockwise.  At every sample the PI-part torque (total command
   minus the applied feed-forward; with no map that is just the command)
   is accumulated into the angle bin of the QUANTIZED encoder angle.
2. Direction pairing cancels friction exactly in the mean:

       CW:   T_pi(theta) ~ +b*w_cal + T_c + (T_cog - T_ff_applied)
       CCW:  T_pi(theta) ~ -b*w_cal - T_c + (T_cog - T_ff_applied)

   so (CW + CCW)/2 = T_cog - T_ff_applied: the NEGATED map error (pass 1,
   with no map: exactly -T_cog) plus the loop's finite disturbance
   rejection residue J*thetadd at the cogging frequency.
3. The per-bin residual is BAND-LIMITED in the angle domain before it is
   accumulated into the map: the raw residual contains the feed-forward
   interpolation ripple (the piecewise-linear lookup cannot follow the
   highest cogging harmonic exactly, which shows up as an order ~180
   signature) and aliased high-order noise.  Real drives learn only the
   cogging orders; so does this calibration (orders <= 4x the highest
   modelled harmonic, well below the 720-bin aliasing edge).
4. Pass 2 repeats the drag with the pass-1 map ACTIVE.  The physical
   cogging is now cancelled inside the applied torque, so the paired PI
   mean is the negated REMAINING map error only - and because the map
   error is ~20x smaller than the cogging, the loop's J*thetadd residue
   shrinks by the same factor.  Accumulating again cuts the error
   geometrically (measured: ~0.8 mN*m after pass 1, ~0.05 after pass 2).

Because the drag is slow (0.3 rad/s -> 18 rad/s cogging fundamental, far
below the ~150 rad/s loop crossover) the acceleration residue is ~1 mN*m
in pass 1 and ~0.05 mN*m in pass 2; the transducer noise (2 mN*m sigma)
averages to ~0.04 mN*m per bin over 24 revolutions per direction.

Calibration runs at 2 kHz (the drag statistics need samples, not the
runtime 10 kHz bandwidth).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .plant import PlantConfig, TWO_PI
from .drive import DriveConfig, VelocityServo
from .feedforward import CompensationMap

LEARN_MAX_ORDER = 240   # band-limit of the learned update (orders per rev)


@dataclass(frozen=True)
class CalibrationConfig:
    n_bins: int = 1440                     # 0.25 deg bins (8 samples/period
    #                                        at the order-180 3rd harmonic)
    omega_cal_rad_s: float = 0.3           # ~2.9 rpm drag speed
    revolutions_per_direction: int = 16
    skip_revolutions: int = 2
    passes: int = 2                        # learning passes (2nd sees pass-1 FF)
    sigma_measurement_nm: float = 2.0e-3   # torque transducer noise, N*m
    sample_rate_hz: float = 2000.0
    seed: int = 9900

    def __post_init__(self):
        if self.n_bins <= 0:
            raise ValueError("n_bins must be positive")
        if self.omega_cal_rad_s <= 0.0:
            raise ValueError("omega_cal_rad_s must be positive")
        if self.revolutions_per_direction < 1:
            raise ValueError("revolutions_per_direction must be >= 1")
        if self.skip_revolutions < 0:
            raise ValueError("skip_revolutions must be non-negative")
        if self.skip_revolutions >= self.revolutions_per_direction:
            raise ValueError("skip_revolutions must be < revolutions_per_direction")
        if self.passes < 1 or self.passes > 2:
            raise ValueError("passes must be 1 or 2")
        if self.sigma_measurement_nm < 0.0:
            raise ValueError("sigma_measurement_nm must be non-negative")
        if self.sample_rate_hz <= 0.0:
            raise ValueError("sample_rate_hz must be positive")


@dataclass
class CalibrationResult:
    map: CompensationMap
    mean_cw_nm: np.ndarray                 # per-bin paired PI means (last pass)
    mean_ccw_nm: np.ndarray
    visits_cw: np.ndarray                  # samples accumulated per bin
    visits_ccw: np.ndarray
    bin_residual_rms_nm: float = 0.0       # vs truth (synthetic study only)
    dc_residual_nm: float = 0.0            # DC of the recovered cogging
    wall_revolutions: float = 0.0          # total revs dragged

    @property
    def min_visits(self) -> int:
        return int(min(self.visits_cw.min(), self.visits_ccw.min()))


def bandlimit(values, max_order: int):
    """Zero out angle-harmonics above max_order in a circular table."""
    spec = np.fft.rfft(values)
    k = np.arange(spec.size)
    spec[k > max_order] = 0.0
    return np.fft.irfft(spec, n=values.size)


def pair_directions(mean_cw, mean_ccw):
    """Direction-paired average: (CW + CCW) / 2 cancels b*w_cal and T_c.

    Applied to the PI-part torque the result is the negated map error.
    Kept as a module function because it IS the calibration's central
    identity - the negative gate breaks exactly this pairing (mutant M3).
    """
    return 0.5 * (mean_cw + mean_ccw)


def _drag_pass(plant_cfg, drive_cfg_cal, cal_cfg, direction_seed_offset,
               ff_map=None):
    """One bidirectional drag at omega_cal. Returns per-bin PI-part means.

    ``ff_map`` (optional) is applied as feed-forward DURING the drag - the
    second learning pass drags with the first pass's map active, so the PI
    part carries only the residual map error.
    """
    rng = np.random.default_rng(cal_cfg.seed + direction_seed_offset)
    n = cal_cfg.n_bins
    sum_cw = np.zeros(n)
    sum_ccw = np.zeros(n)
    vis_cw = np.zeros(n, dtype=np.int64)
    vis_ccw = np.zeros(n, dtype=np.int64)
    total_revs = 0.0
    noise_buf = rng.standard_normal(8192) * cal_cfg.sigma_measurement_nm
    noise_i = 0

    for direction in (+1.0, -1.0):
        servo = VelocityServo(plant_cfg, drive_cfg_cal, map_=ff_map,
                              feedforward=ff_map is not None)
        step = servo.step
        ref = direction * cal_cfg.omega_cal_rad_s
        revs_target = cal_cfg.skip_revolutions + cal_cfg.revolutions_per_direction
        revs_done = 0.0
        theta_prev = servo.plant.theta
        while revs_done < revs_target:
            theta, _omega, t_cmd, t_ff, _wmeas, th_enc, _sat = step(ref)
            # unwrap the step difference: theta is wrapped to [0, 2*pi), a
            # naive abs(theta - theta_prev) adds a phantom revolution at
            # every 2*pi crossing and cuts the drag short
            d = theta - theta_prev
            if d > math.pi:
                d -= TWO_PI
            elif d < -math.pi:
                d += TWO_PI
            revs_done += abs(d) * (0.5 / math.pi)
            theta_prev = theta
            if revs_done < cal_cfg.skip_revolutions:
                continue                      # settling: not recorded
            j = int(th_enc * (n / TWO_PI)) % n
            if noise_i >= noise_buf.size:     # refill the noise block
                noise_buf = rng.standard_normal(8192) * cal_cfg.sigma_measurement_nm
                noise_i = 0
            t_meas = t_cmd - t_ff + noise_buf[noise_i]
            noise_i += 1
            if direction > 0.0:
                sum_cw[j] += t_meas
                vis_cw[j] += 1
            else:
                sum_ccw[j] += t_meas
                vis_ccw[j] += 1
        total_revs += revs_done - cal_cfg.skip_revolutions

    if vis_cw.min() < 1 or vis_ccw.min() < 1:
        raise RuntimeError("calibration left empty angle bins (coverage hole)")
    return sum_cw / vis_cw, sum_ccw / vis_ccw, vis_cw, vis_ccw, total_revs


def run_calibration(plant_cfg: PlantConfig, drive_cfg: DriveConfig,
                    cal_cfg: CalibrationConfig,
                    cogging_truth_fn=None) -> CalibrationResult:
    """Execute the iterative bidirectional drag calibration and build the map."""
    ts_cal = 1.0 / cal_cfg.sample_rate_hz
    # same 2 ms velocity window as the runtime drive: at 2 kHz that is 4
    # samples, a 1 ms effective delay, which keeps the loop phase margin
    drive_cfg_cal = DriveConfig(
        ts_s=ts_cal,
        kp_nm_s_per_rad=drive_cfg.kp_nm_s_per_rad,
        ki_nm_per_rad=drive_cfg.ki_nm_per_rad,
        integral_limit_nm=drive_cfg.integral_limit_nm,
        velocity_window_s=drive_cfg.velocity_window_s,
    )

    def build(values):
        return CompensationMap(
            n_bins=cal_cfg.n_bins, values_nm=values,
            omega_cal_rad_s=cal_cfg.omega_cal_rad_s,
            revolutions_per_direction=cal_cfg.revolutions_per_direction,
            encoder_counts_per_rev=plant_cfg.encoder_counts_per_rev)

    mean_cw, mean_ccw, vis_cw, vis_ccw, total_revs = _drag_pass(
        plant_cfg, drive_cfg_cal, cal_cfg, direction_seed_offset=0,
        ff_map=None)
    # pass 1: paired PI mean = -cogging (negated estimate) + residue;
    # band-limited so the learned table stays on the cogging orders
    map_values = bandlimit(pair_directions(mean_cw, mean_ccw),
                           LEARN_MAX_ORDER)

    if cal_cfg.passes == 2:
        res_cw, res_ccw, _, _, revs2 = _drag_pass(
            plant_cfg, drive_cfg_cal, cal_cfg, direction_seed_offset=1000,
            ff_map=build(map_values))
        map_values = map_values + bandlimit(
            pair_directions(res_cw, res_ccw), LEARN_MAX_ORDER)
        total_revs += revs2

    map_ = build(map_values)                   # values = -(cogging estimate)

    bin_residual_rms = 0.0
    dc_residual = 0.0
    if cogging_truth_fn is not None:
        est_cog = -map_.values_nm              # recovered cogging estimate
        truth = cogging_truth_fn(map_.theta_centers_rad)
        bin_residual_rms = float(np.sqrt(np.mean((est_cog - truth) ** 2)))
        dc_residual = float(np.mean(est_cog))

    return CalibrationResult(
        map=map_,
        mean_cw_nm=mean_cw,
        mean_ccw_nm=mean_ccw,
        visits_cw=vis_cw,
        visits_ccw=vis_ccw,
        bin_residual_rms_nm=bin_residual_rms,
        dc_residual_nm=dc_residual,
        wall_revolutions=total_revs,
    )
