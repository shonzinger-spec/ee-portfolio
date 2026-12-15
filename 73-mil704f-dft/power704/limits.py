"""Disclosed SIMULATED limit table in the spirit of MIL-STD-704F
(steady-state, normal operation).  These are textbook-style limits used
for the monitor demo - NOT a compliance statement about the standard.

  steady-state voltage : 108 .. 118 Vrms (nominal 115)
  frequency (VF)       : 360 .. 800 Hz
  distortion factor    : THD <= 5 %
  single harmonic      : each k>=2 <= 3.5 % of fundamental
  DC content           : |Vdc| <= 0.1 V
"""

from __future__ import annotations

from dataclasses import dataclass

LIMITS = {
    "vrms_min": 108.0,
    "vrms_max": 118.0,
    "freq_min": 360.0,
    "freq_max": 800.0,
    "thd_max": 0.05,
    "single_harmonic_max": 0.035,
    "dc_max": 0.1,
}


@dataclass
class Report:
    vrms: float
    freq: float
    thd: float
    dc: float
    max_harmonic: tuple          # (k, fraction of fundamental)
    violations: list

    @property
    def ok(self) -> bool:
        return not self.violations


def evaluate(vrms: float, freq: float, thd: float, dc: float,
             harmonics: list, lim: dict | None = None) -> Report:
    """harmonics: Vrms amplitudes k=1..N (index 0 = fundamental)."""
    lim = lim if lim is not None else LIMITS   # late binding (gate patches)
    v = []
    if not (lim["vrms_min"] <= vrms <= lim["vrms_max"]):
        v.append(f"voltage {vrms:.2f} Vrms outside "
                 f"{lim['vrms_min']:.0f}-{lim['vrms_max']:.0f}")
    if not (lim["freq_min"] <= freq <= lim["freq_max"]):
        v.append(f"frequency {freq:.2f} Hz outside "
                 f"{lim['freq_min']:.0f}-{lim['freq_max']:.0f}")
    if thd > lim["thd_max"]:
        v.append(f"THD {thd*100:.2f}% > {lim['thd_max']*100:.1f}%")
    if abs(dc) > lim["dc_max"]:
        v.append(f"DC content {dc:.3f} V > {lim['dc_max']} V")
    fund = harmonics[0] if harmonics else 0.0
    max_h = (0, 0.0)
    if fund > 0:
        for k in range(1, len(harmonics)):
            frac = harmonics[k] / fund
            if frac > max_h[1]:
                max_h = (k + 1, frac)
        if max_h[1] > lim["single_harmonic_max"]:
            v.append(f"harmonic {max_h[0]} at {max_h[1]*100:.2f}% of "
                     f"fundamental > {lim['single_harmonic_max']*100:.1f}%")
    return Report(vrms=vrms, freq=freq, thd=thd, dc=dc,
                  max_harmonic=max_h, violations=v)
