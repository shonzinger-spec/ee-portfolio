"""Fiber span model: attenuation, splices, connectors, chromatic and
polarization-mode dispersion accumulation.

All formulas are the standard textbook ones and are stated next to the
code.  "Simulated, open source" - ITU-T G.652-like generic single-mode
fiber, not a measured cable.
"""

from __future__ import annotations

from dataclasses import dataclass

# generic single-mode fiber around 1550 nm (simulation constants)
SPAN_DEFAULTS = {
    "alpha_db_km": 0.20,        # fiber attenuation at 1550 nm
    "splice_loss_db": 0.08,     # per fusion splice
    "splices_per_span": 8,      # 80 km / 10 km cable sections
    "connector_loss_db": 0.5,   # one connector pair per span end
    "dispersion_ps_nm_km": 17.0,   # chromatic dispersion D at 1550 nm
    "pmd_ps_sqrt_km": 0.1,      # PMD coefficient
}


@dataclass
class Span:
    """One fiber span between two amplifiers."""

    length_km: float
    alpha_db_km: float = SPAN_DEFAULTS["alpha_db_km"]
    splice_loss_db: float = SPAN_DEFAULTS["splice_loss_db"]
    splices: int = SPAN_DEFAULTS["splices_per_span"]
    connector_loss_db: float = SPAN_DEFAULTS["connector_loss_db"]
    dispersion_ps_nm_km: float = SPAN_DEFAULTS["dispersion_ps_nm_km"]
    pmd_ps_sqrt_km: float = SPAN_DEFAULTS["pmd_ps_sqrt_km"]

    def loss_db(self) -> float:
        """Total span loss: alpha * L + splices + connectors (all in dB)."""
        return (self.alpha_db_km * self.length_km
                + self.splice_loss_db * self.splices
                + self.connector_loss_db)

    def chromatic_dispersion_ps_nm(self) -> float:
        """Accumulated chromatic dispersion: D * L  [ps/nm]."""
        return self.dispersion_ps_nm_km * self.length_km

    def pmd_ps(self) -> float:
        """Differential group delay: D_pmd * sqrt(L)  [ps] (PMD adds in
        quadrature over spans, i.e. proportional to sqrt of total km)."""
        return self.pmd_ps_sqrt_km * (self.length_km ** 0.5)
