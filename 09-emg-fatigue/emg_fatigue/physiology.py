"""Synthetic muscle physiology for surface-EMG fatigue simulations.

Motor-unit pool. N_MU motor units are indexed by size s_k in (0, 1] (Henneman's size
principle: small, slow units first). Unit k carries

    recruitment threshold   theta_k = s_k                                       (1)
    baseline conduction     v0_k    = CV_MIN + (CV_MAX - CV_MIN) * s_k          (2)
    twitch force            f0_k    = F_REF * s_k ** TWITCH_GAMMA                (3)
    MUAP amplitude          a_k     = A_REF * (A_MIN_FRAC + s_k) * exp(-d_k / ATT_LEN_MM)

with depth d_k drawn per unit. Firing follows the classic onion-shell law: once the common
drive D exceeds theta_k the unit fires at

    r_k(D, t) = clip(R_MIN + (R_MAX - R_MIN) * (D - theta_k) / (1 - theta_k),
                     R_MIN, R_MAX) * (1 - RHO_RATE * fatigue_k(t))               (4)

so rates saturate at R_MAX and freshly recruited units start at R_MIN.

Fatigue. Within one sustained contraction the fatigue dose grows linearly,

    DOSE(t)   = LAMBDA_SUBJ * t                                                 (5)
    fatigue_k = clip(DOSE(t) * (1 + PHI_FATIGUE * (s_k - 0.5)), 0.0, FATIGUE_CAP)

where LAMBDA_SUBJ is the subject's planted fatigue rate (1/s) and larger units fatigue
faster (PHI_FATIGUE > 0, type-II like). Fatigue acts on the two quantities the spectrum
and the force see:

    conduction velocity   v_k(t) = v0_k * (1 - ETA_CV * fatigue_k(t))           (6)
    twitch force          f_k(t) = f0_k * (1 - PSI_FORCE * fatigue_k(t))        (7)

Equation (6) is the spectral-shift mechanism: the MUAP's spatial profile is fixed, so the
time the profile needs to pass an electrode scales with 1/v_k and every temporal feature
of the MUAP - hence its spectral moments - scales with v_k (see synth.py).

Force servo. Total normalized force is

    F(D, t) = sum_{k: D >= theta_k} f_k(t) * r_k(D, t) / F_MVC                   (8)

with F_MVC the force at drive 1.0 with no fatigue (100 % MVC). The servo integrates the
error against a trembling, drifting target

    F_tgt(t) = F_NOM * (1 + tremor(t) + drift(t))                               (9)
    D(t+dt)  = clip(D(t) + KI_DRIVE * (F_tgt(t) - F(D, t)) * dt, 0.0, D_MAX)

and starts from the drive D_INIT that solves F(D, 0) = F_NOM exactly (bisection on (8),
which is monotone in D), so the integral term only cancels the fatigue drift. Task
exhaustion caps the reachable drive (the subject can no longer produce force) and the
force sags below target while the target stays put.

Planted ground truth. The fatigue index the spectrum should show is the normalized
downward slope of the power-weighted pool mean frequency,

    MNF_pool(t) = sum_k W_k * MNF_k0 * (v_k(t) / v0_k) / sum_k W_k              (10)
    planted_fatigue_index = -(dMNF_pool/dt) / MNF_pool(0)
                          = sum_k W_k * MNF_k0 * lambda_k / sum_k W_k * MNF_k0  (11)

with power weights W_k = (a_k)^2 * mean_rate_k and lambda_k = LAMBDA_SUBJ * (1 +
PHI_FATIGUE * (s_k - 0.5)) the per-unit fractional conduction-velocity drop rate. Because
every temporal feature of a MUAP scales with v_k, the spectral first moment of each unit
scales exactly with v_k, so (11) is the exact planted slope up to the slowly changing
weights (fresh recruitment), which is exactly the second-order effect the estimator must
be robust to. mean_rate_k comes from the servo simulation itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import signal as sp_signal

# --- pool constants (equations 1-3) ---
N_MU = 40                        # active motor units in the simulated pool
N_MU_BACKGROUND = 12             # deep, low-level units of neighbouring musculature
CV_MIN_M_S = 3.0                 # small (type-I like) units
CV_MAX_M_S = 5.6                 # large (type-II like) units
CV_LOG_SPREAD = 0.06             # per-unit log-normal spread around the size trend
TWITCH_GAMMA = 1.8               # f0 ~ s^1.8: force lives in the large units
A_REF_UV = 130.0                 # MUAP amplitude scale at the surface, large unit, shallow
A_MIN_FRAC = 0.6
ATT_LEN_MM = 9.0                 # tissue attenuation length for depth
DEPTH_RANGE_MM = (3.0, 16.0)     # active units sit 3-16 mm deep
BACKGROUND_DEPTH_MM = (18.0, 26.0)
BACKGROUND_AMP_FRAC = 0.18       # crosstalk background is much weaker
MUAP_SIGMA_MIN_MM = 5.0          # spatial MUAP width, small units
MUAP_SIGMA_SIZE_MM = 5.0         # extra width per unit of size
MUAP_SIGMA_LOG_SPREAD = 0.10
TRIPHASIC_FRAC = 0.4             # share of units with a triphasic (3rd-derivative) profile

# --- firing law (equation 4) ---
R_MIN_HZ = 8.0
R_MAX_HZ = 32.0
RHO_RATE = 0.25                  # firing-rate decline at full fatigue
JITTER_ISI_FRAC = 0.18           # gaussian isi jitter (relative), refractory-limited
REFRACTORY_S = 0.022             # hard floor on the interspike interval

# --- fatigue (equations 5-7) ---
FATIGUE_BETA = 1.5               # dose-response exponent: lambda ~ (%MVC / 40)^1.5
LAMBDA_REF_40_PER_S = 0.0031     # planted fatigue rate at 40 % MVC
LAMBDA_LOG_SPREAD = 0.12         # subject-to-subject spread of the planted rate
PHI_FATIGUE = 0.6                # larger units fatigue faster: lambda_k = lambda*(1+phi(s-1/2))
ETA_CV = 1.0                     # conduction-velocity drop fraction per unit of fatigue
FATIGUE_CAP = 0.50               # fatigue saturates here (v_k never below 50 % of v0)
PSI_FORCE = 0.45                 # twitch-force decline fraction at full fatigue

# --- force servo (equations 8-9) ---
KI_DRIVE = 0.9                   # 1/s integral gain on the normalized force error
SERVO_DT_S = 0.02                # control period
D_MAX = 1.05                     # drive ceiling (all units recruited and saturated)
TREMOR_SD = 0.025                # 8-12 Hz physiological tremor, fraction of target
TREMOR_BAND_HZ = (7.0, 12.0)
DRIFT_SD = 0.012                 # slow target drift, fraction
DRIFT_TAU_S = 8.0                # drift time constant (Ornstein-Uhlenbeck)
FORCE_NOISE_SD_FRAC = 0.004      # force-transducer noise, fraction of MVC


@dataclass(frozen=True)
class Subject:
    """One synthetic subject: a fixed motor-unit pool, task level and fatigue rate.

    The pool arrays are drawn once per subject (with the subject's own seed) so that a
    test-retest repeat of the same Subject with a different simulation seed re-uses the
    identical physiology and only re-rolls the spike trains and noise.
    """

    pct_mvc: float                        # sustained target, % of maximal voluntary force
    lambda_subj_per_s: float              # planted fatigue rate at pool level (equation 5)
    size: np.ndarray = field(default_factory=lambda: np.empty(0))       # s_k, ascending
    cv0_m_s: np.ndarray = field(default_factory=lambda: np.empty(0))    # v0_k, equation (2)
    twitch_f0: np.ndarray = field(default_factory=lambda: np.empty(0))  # f0_k, equation (3)
    amp_uv: np.ndarray = field(default_factory=lambda: np.empty(0))     # a_k (before depth)
    depth_mm: np.ndarray = field(default_factory=lambda: np.empty(0))   # d_k
    muap_sigma_mm: np.ndarray = field(default_factory=lambda: np.empty(0))
    triphasic: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=bool))
    is_background: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=bool))
    tremor_sd: float = TREMOR_SD
    drift_sd: float = DRIFT_SD

    @property
    def n_mu(self) -> int:
        return int(self.size.size)

    @property
    def lambda_per_mu(self) -> np.ndarray:
        """Per-unit fatigue rate lambda_k, equations (5) with the size boost; 0 for background."""
        boost = 1.0 + PHI_FATIGUE * (self.size - 0.5)
        return np.where(self.is_background, 0.0, self.lambda_subj_per_s * boost)


def validate_subject(subject: Subject) -> None:
    """Reject impossible task/physiology parameter combinations with ValueError."""
    if not 5.0 <= subject.pct_mvc <= 95.0:
        raise ValueError("target force outside 5-95 %MVC")
    if subject.lambda_subj_per_s < 0.0:
        raise ValueError("planted fatigue rate must be >= 0")
    if subject.lambda_subj_per_s * subject.n_mu > 100.0 * FATIGUE_CAP:
        raise ValueError("planted fatigue rate would saturate the pool instantly")
    if subject.n_mu < 2:
        raise ValueError("pool needs at least two motor units")
    if np.any(subject.cv0_m_s <= 0.5) or np.any(subject.cv0_m_s > 12.0):
        raise ValueError("conduction velocities outside 0.5-12 m/s")
    if np.any(subject.twitch_f0 <= 0.0) or np.any(subject.amp_uv <= 0.0):
        raise ValueError("twitch forces and MUAP amplitudes must be positive")
    if np.any(subject.depth_mm < 0.0):
        raise ValueError("depths must be non-negative")
    if np.any(subject.muap_sigma_mm <= 0.5):
        raise ValueError("MUAP spatial widths must exceed 0.5 mm")
    if not 0.0 <= subject.tremor_sd <= 0.2 or not 0.0 <= subject.drift_sd <= 0.2:
        raise ValueError("tremor and drift fractions outside 0-0.2")


def sample_subject(rng: np.random.Generator, pct_mvc: float | None = None,
                   lambda_subj_per_s: float | None = None,
                   n_mu: int = N_MU, n_background: int = N_MU_BACKGROUND) -> Subject:
    """Draw one subject: task level, planted fatigue rate and a fixed MU pool.

    pct_mvc defaults to U(20, 80); the planted rate follows the dose-response law
    LAMBDA_REF_40_PER_S * (pct/40)^FATIGUE_BETA with log-normal subject spread.
    """
    if pct_mvc is None:
        pct_mvc = float(rng.uniform(20.0, 80.0))
    if lambda_subj_per_s is None:
        lambda_subj_per_s = (LAMBDA_REF_40_PER_S * (pct_mvc / 40.0) ** FATIGUE_BETA
                             * float(np.exp(rng.normal(0.0, LAMBDA_LOG_SPREAD))))
    n_total = n_mu + n_background
    size = (np.arange(n_total) + 0.5) / n_total              # ascending, in (0, 1)
    size[:n_mu] = size[:n_mu] * n_total / n_mu               # active pool spans full range
    size[n_mu:] = np.linspace(0.05, 0.45, n_background)      # background units are small/slow
    cv0 = CV_MIN_M_S + (CV_MAX_M_S - CV_MIN_M_S) * size
    cv0 = cv0 * np.exp(rng.normal(0.0, CV_LOG_SPREAD, n_total))
    background_cv = rng.uniform(3.0, 4.2, n_background)
    cv0[n_mu:] = background_cv
    depth = np.concatenate([rng.uniform(*DEPTH_RANGE_MM, n_mu),
                            rng.uniform(*BACKGROUND_DEPTH_MM, n_background)])
    sigma = (MUAP_SIGMA_MIN_MM + MUAP_SIGMA_SIZE_MM * size
             * np.exp(rng.normal(0.0, MUAP_SIGMA_LOG_SPREAD, n_total)))
    amp = (A_REF_UV * (A_MIN_FRAC + size)
           * np.exp(rng.normal(0.0, 0.08, n_total)))
    amp[n_mu:] *= BACKGROUND_AMP_FRAC
    subject = Subject(
        pct_mvc=float(pct_mvc),
        lambda_subj_per_s=float(lambda_subj_per_s),
        size=size,
        cv0_m_s=cv0,
        twitch_f0=np.asarray(size, dtype=float) ** TWITCH_GAMMA,
        amp_uv=amp,
        depth_mm=depth,
        muap_sigma_mm=sigma,
        triphasic=rng.uniform(0.0, 1.0, n_total) < TRIPHASIC_FRAC,
        is_background=np.zeros(n_total, dtype=bool),
        tremor_sd=TREMOR_SD * float(rng.uniform(0.7, 1.3)),
        drift_sd=DRIFT_SD * float(rng.uniform(0.7, 1.3)),
    )
    subject.is_background[n_mu:] = True
    validate_subject(subject)
    return subject


def firing_rates_hz(drive: float, subject: Subject, fatigue: np.ndarray) -> np.ndarray:
    """Onion-shell firing rates r_k(D, t) in Hz for every unit, equation (4)."""
    theta = subject.size
    active = drive >= theta
    denom = np.maximum(1.0 - theta, 1e-6)
    raw = R_MIN_HZ + (R_MAX_HZ - R_MIN_HZ) * (drive - theta) / denom
    rates = np.clip(raw, R_MIN_HZ, R_MAX_HZ) * (1.0 - RHO_RATE * fatigue)
    return np.where(active, rates, 0.0)


def fatigue_at(t_s: np.ndarray | float, subject: Subject) -> np.ndarray:
    """Per-unit fatigue fatigue_k(t), equations (5): linear dose with a hard cap."""
    dose = subject.lambda_subj_per_s * np.asarray(t_s, dtype=float)
    fatigue = dose[..., None] * (1.0 + PHI_FATIGUE * (subject.size - 0.5))
    return np.clip(fatigue, 0.0, FATIGUE_CAP)


def conduction_velocity_m_s(subject: Subject, fatigue: np.ndarray) -> np.ndarray:
    """Instantaneous conduction velocities v_k(t) in m/s, equation (6)."""
    return subject.cv0_m_s * (1.0 - ETA_CV * fatigue)


def twitch_forces(subject: Subject, fatigue: np.ndarray) -> np.ndarray:
    """Instantaneous twitch forces f_k(t), equation (7)."""
    return subject.twitch_f0 * (1.0 - PSI_FORCE * fatigue)


def total_force_norm(subject: Subject, drive: float, fatigue: np.ndarray) -> float:
    """Normalized force F(D, t) in MVC fractions, equation (8), with F_MVC folded in.

    F_MVC is defined as the total force at drive D_MAX with zero fatigue, so F is 1.0 at
    the maximal drive of a fresh muscle and the task target is a fraction of that.
    """
    rates = firing_rates_hz(drive, subject, fatigue)
    forces = twitch_forces(subject, fatigue)
    return float(np.sum(forces * rates))


def mvc_force_norm(subject: Subject) -> float:
    """F_MVC: force at full drive with a fresh muscle (the 100 % MVC reference)."""
    return total_force_norm(subject, D_MAX, np.zeros(subject.n_mu))


def solve_drive(subject: Subject, target_frac: float, fatigue: np.ndarray) -> float:
    """Drive D with F(D, t) = target_frac in MVC fractions (bisection; F is monotone in D)."""
    if not 0.0 < target_frac < 1.2:
        raise ValueError("target force fraction must lie in (0, 1.2)")
    f_mvc = mvc_force_norm(subject)
    lo, hi = 0.0, D_MAX
    if total_force_norm(subject, hi, fatigue) / f_mvc < target_frac:
        return hi
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if total_force_norm(subject, mid, fatigue) / f_mvc < target_frac:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


@dataclass
class ServoTrace:
    """Recorded servo state: drive and normalized force on the control grid."""

    time_s: np.ndarray
    drive: np.ndarray
    force_frac: np.ndarray
    target_frac: np.ndarray
    drive_cap: np.ndarray

    def mean_rate_per_mu(self, subject: Subject) -> np.ndarray:
        """Time-mean firing rate per unit over the contraction (planted-truth weights)."""
        fat = fatigue_at(self.time_s, subject)                     # (n, n_mu)
        theta = subject.size[None, :]
        raw = R_MIN_HZ + (R_MAX_HZ - R_MIN_HZ) * (self.drive[:, None] - theta) / (1.0 - theta)
        rates = np.clip(raw, R_MIN_HZ, R_MAX_HZ) * (1.0 - RHO_RATE * fat)
        return np.mean(np.where(self.drive[:, None] >= theta, rates, 0.0), axis=0)


def run_servo(subject: Subject, duration_s: float, rng: np.random.Generator,
              exhaustion_s: float | None = None) -> ServoTrace:
    """Closed-loop force servo over one sustained contraction, equations (8)-(9).

    The target trembles (7-12 Hz band-limited noise) and drifts (Ornstein-Uhlenbeck).
    Task exhaustion caps the reachable drive from exhaustion_s on: the force sags below
    the unchanged target, which is what the fatigue monitor's force channel sees.
    """
    dt = SERVO_DT_S
    time_s = np.arange(0.0, duration_s + dt / 2, dt)
    n = time_s.size
    f_mvc = mvc_force_norm(subject)
    target = np.full(n, subject.pct_mvc / 100.0)

    # tremor: white noise band-passed to the physiological 7-12 Hz band
    white = rng.normal(0.0, 1.0, n)
    sos_tremor = sp_signal.butter(2, TREMOR_BAND_HZ, btype="bandpass", fs=1.0 / dt, output="sos")
    tremor = sp_signal.sosfiltfilt(sos_tremor, white)
    tremor *= subject.tremor_sd / max(float(np.std(tremor)), 1e-9)
    # drift: Ornstein-Uhlenbeck random walk with tau = DRIFT_TAU_S
    drift = np.zeros(n)
    ou_sigma = subject.drift_sd * np.sqrt(2.0 * dt / DRIFT_TAU_S)
    noise = rng.normal(0.0, ou_sigma, n)
    for i in range(1, n):
        drift[i] = drift[i - 1] + (-drift[i - 1] * dt / DRIFT_TAU_S + noise[i])
    target_eff = np.clip(target * (1.0 + tremor + drift), 0.02, 1.0)

    drive_cap = np.full(n, D_MAX)
    if exhaustion_s is not None:
        collapse = 1.0 - 0.55 * np.clip((time_s - exhaustion_s) / 2.0, 0.0, 1.0)
        drive_cap = np.minimum(drive_cap, D_MAX * np.where(time_s >= exhaustion_s, collapse, 1.0))

    fatigue0 = fatigue_at(0.0, subject)
    drive = np.empty(n)
    force = np.empty(n)
    d = solve_drive(subject, float(target_eff[0]), fatigue0)
    for i, t in enumerate(time_s):
        fat = fatigue_at(float(t), subject)
        d = float(np.clip(d + KI_DRIVE * (target_eff[i] * f_mvc
                                          - total_force_norm(subject, d, fat)) / f_mvc * dt,
                          0.0, drive_cap[i]))
        drive[i] = d
        force[i] = total_force_norm(subject, d, fat) / f_mvc
    force_noisy = force + rng.normal(0.0, FORCE_NOISE_SD_FRAC, n)
    return ServoTrace(time_s, drive, np.clip(force_noisy, 0.0, None), target, drive_cap)
