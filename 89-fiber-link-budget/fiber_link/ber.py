"""BER model for the ASE-limited OOK receiver.

Disclosed engineering approximation: with the Gaussian noise model of an
optically amplified OOK link the Q factor scales with the square root of
the linear OSNR, Q = sqrt(OSNR_lin), and

    BER = 0.5 * erfc(Q / sqrt(2)).

This reproduces the standard rule of thumb (BER 1e-12 needs about
17 dB OSNR in 0.1 nm for 10 Gb/s OOK).  Simulation only - not a
measurement of any receiver.
"""

from __future__ import annotations

import math


def q_from_osnr_db(osnr_db: float) -> float:
    """Q factor from OSNR in dB (Q = sqrt(OSNR_lin))."""
    return math.sqrt(10.0 ** (osnr_db / 10.0))


def ber_from_q(q: float) -> float:
    """BER = 0.5 * erfc(Q / sqrt(2))."""
    return 0.5 * math.erfc(q / math.sqrt(2.0))


def ber_from_osnr_db(osnr_db: float) -> float:
    return ber_from_q(q_from_osnr_db(osnr_db))


def ber_curve(tx_dbms: list[float], link) -> list[float]:
    """BER vs TX power for a fixed link (penalty folded into OSNR)."""
    out = []
    for tx in tx_dbms:
        link.tx_power_dbm = float(tx)
        r = link.result()
        out.append(ber_from_osnr_db(r.osnr_eff_db))
    return out
