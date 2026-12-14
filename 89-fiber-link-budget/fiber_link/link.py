"""Cascaded-span link model: power budget, OSNR, dispersion, PMD.

Topology: TX -> span -> EDFA -> span -> EDFA -> ... -> RX, with each
EDFA gain set equal to the preceding span loss, so the signal power
entering every span equals the TX power.

Models (all textbook, simulated constants):
  * power budget:  rx = tx - sum(span losses) + sum(edfa gains)
  * OSNR per amplifier (ASE in the 0.1 nm reference bandwidth):
        OSNR_i = P_in / P_ase,i     (linear)
    cascade (noise powers add):  1/OSNR = sum(1/OSNR_i)
  * chromatic dispersion accumulates linearly:  CD = D * L_total [ps/nm]
    pulse broadening  d_tau = CD * source linewidth [ps]
    Gaussian power penalty  P_dB = 5*log10(1 + (d_tau/T_bit)^2)
  * PMD accumulates in quadrature over the link:  PMD = D_pmd*sqrt(L) [ps]
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .edfa import EDFA
from .fiber import Span


def dbm_to_w(dbm: float) -> float:
    return 10.0 ** (dbm / 10.0) * 1e-3


def w_to_dbm(w: float) -> float:
    return 10.0 * math.log10(max(w, 1e-30) / 1e-3)


@dataclass
class LinkResult:
    n_spans: int
    raw_loss_db: float                 # sum of span losses (no amps)
    rx_power_dbm: float                # after EDFA chain (= tx when G=L)
    sensitivity_dbm: float
    margin_db: float                   # rx - dispersion penalty - sensitivity
    osnr_db: float                     # cascaded OSNR (0.1 nm ref BW)
    span_osnr_db: list = field(default_factory=list)
    total_km: float = 0.0
    cd_ps_nm: float = 0.0              # accumulated chromatic dispersion
    pmd_ps: float = 0.0                # accumulated PMD
    disp_penalty_db: float = 0.0       # Gaussian power penalty
    bitrate_gbps: float = 10.0
    linewidth_nm: float = 0.01
    osnr_eff_db: float = 0.0           # OSNR after dispersion penalty


class Link:
    """A chain of identical spans with an EDFA after each span."""

    def __init__(self, tx_power_dbm: float, n_spans: int,
                 span: Span | None = None, edfa_nf_db: float = 4.5,
                 bitrate_gbps: float = 10.0, linewidth_nm: float = 0.01,
                 sensitivity_dbm: float = -21.0):
        self.tx_power_dbm = float(tx_power_dbm)
        self.span = span if span is not None else Span(80.0)
        self.n_spans = int(n_spans)
        self.edfa = EDFA(gain_db=self.span.loss_db(),
                         noise_figure_db=edfa_nf_db)
        self.bitrate_gbps = float(bitrate_gbps)
        self.linewidth_nm = float(linewidth_nm)
        self.sensitivity_dbm = float(sensitivity_dbm)

    # ------------------------------------------------------------------
    def span_osnr_lin(self) -> float:
        """OSNR contributed by one span+EDFA pair (linear).

        Signal power at the amplifier output = TX power (G = L), ASE
        power from the EDFA model: OSNR = P_tx / P_ase.
        """
        p_tx = dbm_to_w(self.tx_power_dbm)
        return p_tx / self.edfa.ase_power_w()

    def result(self) -> LinkResult:
        n = self.n_spans
        loss = self.span.loss_db()
        raw_loss = loss * n
        # amps restore the power after every span: rx = tx
        rx = self.tx_power_dbm
        osnr_span = 10 * math.log10(self.span_osnr_lin())
        # cascade: noise powers add -> 1/OSNR = n / OSNR_span
        osnr_total_lin = self.span_osnr_lin() / n
        osnr_db = 10 * math.log10(osnr_total_lin)
        total_km = self.span.length_km * n
        cd = self.span.chromatic_dispersion_ps_nm() * n
        # PMD of identical spans adds in quadrature: sqrt(sum(PMD_i^2))
        pmd = math.sqrt(n * self.span.pmd_ps() ** 2)
        t_bit_ps = 1e12 / (self.bitrate_gbps * 1e9)
        d_tau_ps = cd * self.linewidth_nm
        penalty = 5.0 * math.log10(1.0 + (d_tau_ps / t_bit_ps) ** 2)
        margin = rx - penalty - self.sensitivity_dbm
        return LinkResult(
            n_spans=n, raw_loss_db=raw_loss, rx_power_dbm=rx,
            sensitivity_dbm=self.sensitivity_dbm, margin_db=margin,
            osnr_db=osnr_db,
            span_osnr_db=[osnr_span] * n,
            total_km=total_km, cd_ps_nm=cd, pmd_ps=pmd,
            disp_penalty_db=penalty, bitrate_gbps=self.bitrate_gbps,
            linewidth_nm=self.linewidth_nm,
            osnr_eff_db=osnr_db - penalty,
        )

    def dispersion_limited_reach_km(self) -> float:
        """Distance at which d_tau equals one bit period:
        L_max = T_bit / (D * d_lambda)  [km]."""
        t_bit_ps = 1e12 / (self.bitrate_gbps * 1e9)
        return t_bit_ps / (self.span.dispersion_ps_nm_km
                           * self.linewidth_nm)
