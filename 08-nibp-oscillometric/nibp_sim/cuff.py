"""Cuff pneumatics: bladder compliance, inflation pump, bleed valve, tissue creep and the sensor.

The cuff is a sealed pneumatic system of bladder volume V_CUFF_ML at gauge pressure P. Its
effective volume compliance (mL per mmHg) has an air share from Boyle's law and a wall share
from the bladder and wrap elasticity, which stiffens as the pressure rises:

    C_total(P) = C_WALL0 * exp(-P / WALL_SCALE_MMHG) + V_CUFF_ML / (P_ATM_MMHG + P)     (8)

A net airflow Q (mL/s, positive into the bladder) changes the pressure by

    dP/dt = Q / C_total(P)                                                              (9)

The pump delivers Q_PUMP_ML_S when on. The bleed valve is a variable conductance G
(mL per s per mmHg) venting to atmosphere, Q_valve = G * P; a servo controller in monitor.py
adjusts G to hold the commanded deflation rate. Tissue stress-relaxation ("creep") makes the
arm absorb a small extra volume after each inflation, decaying exponentially from the end of
inflation with time constant TAU_CREEP_S:

    Q_creep(t) = V_CREEP_ML / TAU_CREEP_S * exp(-(t - t_inflate_end) / TAU_CREEP_S)     (10)

Heartbeat coupling: the monitor computes the pulsatile volume the artery displaces into the
cuff (physiology.beat_volume_norm scaled by the beat's volume) and the plant turns it into a
pressure rise dP = +dV / C_total (the expanding artery compresses the cuff air).

Faults (all off by default): a cuff/hose leak adds the conductance LEAK_CONDUCTANCE always; a
kinked hose multiplies every valve conductance by KINK_VALVE_FACTOR (the servo cannot vent);
a stuck pump keeps pumping regardless of the command. The plant carries a purely mechanical
relief valve at MECHANICAL_RELIEF_MMHG, independent of any software, as the last-resort
overpressure protection.

The pressure sensor samples the true pressure with Gaussian noise and quantises to
ADC_STEP_MMHG.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# --- cuff hardware constants (equations 8-10) ---
C_WALL0_ML_MMHG = 0.55          # bladder + wrap compliance at P = 0
WALL_SCALE_MMHG = 250.0         # e-folding scale of the wall stiffening
CUFF_VOLUME_ML = 400.0          # bladder air volume at atmospheric pressure
P_ATM_MMHG = 760.0
Q_PUMP_ML_S = 26.0              # pump delivery when on
VALVE_G_MAX = 0.20              # mL/(s mmHg), fully open bleed valve
VALVE_G_EXHAUST = 0.35          # mL/(s mmHg), fast-exhaust path for aborts
V_CREEP_ML = 3.0                # total volume the tissue absorbs by stress relaxation
TAU_CREEP_S = 6.0               # creep time constant

# --- sensor ---
ADC_STEP_MMHG = 0.1             # sensor LSB
SENSOR_NOISE_SD_MMHG = 0.2      # 1-sigma sensor noise

# --- mechanical last-resort relief (independent of the monitor software) ---
MECHANICAL_RELIEF_MMHG = 330.0
RELIEF_CONDUCTANCE = 2.5        # mL/(s mmHg) once the relief opens


@dataclass(frozen=True)
class Faults:
    """Fault conditions injected into a simulated cycle (all default to healthy)."""

    leak_conductance: float = 0.0       # mL/(s mmHg), always-open extra path
    kink_valve_factor: float = 1.0      # multiply every valve conductance (kinked hose << 1)
    pump_stuck_on: bool = False         # pump ignores the off command (runaway inflation)
    valve_ignored: bool = False         # valve driver dead: commands have no effect
    weak_pulse_factor: float = 1.0      # scales the arterial pulse volume (low perfusion)
    motion_start_s: float | None = None  # motion artefact window on the pressure line
    motion_stop_s: float | None = None
    motion_amp_mmhg: float = 0.0

    def __post_init__(self):
        if self.leak_conductance < 0:
            raise ValueError("leak conductance must be >= 0")
        if not 0.0 < self.kink_valve_factor <= 1.0:
            raise ValueError("kink valve factor must be in (0, 1]")
        if self.weak_pulse_factor <= 0:
            raise ValueError("weak pulse factor must be > 0")
        if (self.motion_start_s is None) != (self.motion_stop_s is None):
            raise ValueError("motion window needs both start and stop")
        if self.motion_start_s is not None and self.motion_stop_s <= self.motion_start_s:
            raise ValueError("motion window stop must be after start")
        if self.motion_start_s is not None and self.motion_amp_mmhg <= 0:
            raise ValueError("motion window needs a positive amplitude")


def cuff_compliance_ml_mmhg(p_gauge_mmhg):
    """Total cuff volume compliance C_total(P), equation (8)."""
    p_gauge_mmhg = np.asarray(p_gauge_mmhg, dtype=float)
    wall = C_WALL0_ML_MMHG * np.exp(-p_gauge_mmhg / WALL_SCALE_MMHG)
    air = CUFF_VOLUME_ML / (P_ATM_MMHG + p_gauge_mmhg)
    return wall + air


class CuffPlant:
    """State of the pneumatic system; advanced one sample at a time by the monitor loop."""

    def __init__(self, faults: Faults | None = None):
        self.faults = faults or Faults()
        self.pressure_mmhg = 0.0        # gauge pressure inside the bladder
        self.time_s = 0.0
        self.inflate_end_s: float | None = None   # creep clock starts when inflation stops
        self.relief_open_s: float | None = None   # set the first time the mechanical relief opens
        self.emergency_exhaust = False  # direct-acting exhaust solenoid (overpressure response)
        self.pump_disabled = False      # pump power relay opened by the overpressure response
        self.max_pressure_mmhg = 0.0

    def bleed_rate_mmhg_s(self, p_mmhg: float, valve_g: float) -> float:
        """Deflation rate the valve (plus any leak) alone would give at pressure P, equation (9)."""
        g_total = (valve_g + self.faults.leak_conductance) * self.faults.kink_valve_factor
        return g_total * p_mmhg / float(cuff_compliance_ml_mmhg(p_mmhg))

    def creep_flow_ml_s(self, t_s: float) -> float:
        """Tissue stress-relaxation uptake, equation (10), zero before inflation ends."""
        if self.inflate_end_s is None or t_s <= self.inflate_end_s:
            return 0.0
        return (V_CREEP_ML / TAU_CREEP_S
                * float(np.exp(-(t_s - self.inflate_end_s) / TAU_CREEP_S)))

    def step(self, dt_s: float, pump_on: bool, valve_g: float, arterial_dv_ml: float = 0.0) -> float:
        """Advance one sample; returns the true bladder pressure in mmHg.

        arterial_dv_ml is the volume the artery takes out of the bladder over this step
        (positive: artery expands, cuff pressure rises). The emergency exhaust solenoid is
        wired directly to the monitor's overpressure comparator, so it works even when the
        valve driver is dead (faults.valve_ignored).
        """
        if dt_s <= 0:
            raise ValueError("time step must be positive")
        p = self.pressure_mmhg
        q_in = Q_PUMP_ML_S if ((pump_on or self.faults.pump_stuck_on) and not self.pump_disabled) else 0.0
        g_total = (0.0 if self.faults.valve_ignored else valve_g)
        g_total = (g_total + self.faults.leak_conductance) * self.faults.kink_valve_factor
        if self.emergency_exhaust:
            g_total += VALVE_G_EXHAUST
        if self.pressure_mmhg >= MECHANICAL_RELIEF_MMHG:
            g_total += RELIEF_CONDUCTANCE
            if self.relief_open_s is None:
                self.relief_open_s = self.time_s
        q_out = g_total * p + self.creep_flow_ml_s(self.time_s)
        compliance = float(cuff_compliance_ml_mmhg(p))
        dp = (q_in - q_out) / compliance * dt_s + arterial_dv_ml / compliance
        self.pressure_mmhg = float(max(p + dp, 0.0))
        self.time_s += dt_s
        self.max_pressure_mmhg = max(self.max_pressure_mmhg, self.pressure_mmhg)
        return self.pressure_mmhg

    def exhaust(self) -> float:
        """Dump the cuff through the fast-exhaust path until empty (used at cycle end/abort)."""
        while self.pressure_mmhg > 1.0:
            self.step(0.02, False, VALVE_G_EXHAUST)
        return self.pressure_mmhg


def quantise_sensor_mmhg(pressure_mmhg: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Pressure sensor model: additive Gaussian noise, then quantisation to the ADC step."""
    noisy = np.asarray(pressure_mmhg, dtype=float) + rng.normal(0.0, SENSOR_NOISE_SD_MMHG, np.shape(pressure_mmhg))
    return np.round(noisy / ADC_STEP_MMHG) * ADC_STEP_MMHG


# --- motion artefact model ---------------------------------------------------------------
# Patient or probe movement shakes the cuff and hose: pressure wiggles appear in the same
# 0.5-8 Hz band as the pulse, several times larger than the oscillations, plus isolated
# transients. Modelled as three in-band tones with random phase under a raised-cosine window
# and a sparse impulse train, generated from the run's rng so each episode is reproducible.
MOTION_TONE_FREQS_HZ = (0.8, 1.7, 3.1)
MOTION_RAMP_S = 0.4


def motion_waveform_mmhg(t_s, faults: Faults, rng: np.random.Generator) -> np.ndarray:
    """Motion disturbance on the pressure line (mmHg) inside the fault's window, else zeros."""
    t_s = np.asarray(t_s, dtype=float)
    if faults.motion_start_s is None or faults.motion_amp_mmhg <= 0:
        return np.zeros(t_s.shape)
    inside = (t_s >= faults.motion_start_s) & (t_s <= faults.motion_stop_s)
    edge = np.clip(np.minimum(t_s - faults.motion_start_s, faults.motion_stop_s - t_s)
                   / MOTION_RAMP_S, 0.0, 1.0)
    window = inside * (0.5 - 0.5 * np.cos(np.pi * edge))
    tones = sum(np.sin(2.0 * np.pi * f * t_s + rng.uniform(0.0, 2.0 * np.pi))
                for f in MOTION_TONE_FREQS_HZ) / len(MOTION_TONE_FREQS_HZ)
    impulses = np.zeros(t_s.shape)
    for _ in range(12):
        t_hit = rng.uniform(faults.motion_start_s, faults.motion_stop_s)
        hit = np.exp(-0.5 * ((t_s - t_hit) / 0.02) ** 2)
        impulses += rng.normal(0.0, 0.7) * hit
    return faults.motion_amp_mmhg * window * (tones + 0.8 * impulses)
