"""wpt - 85 kHz EV wireless power transfer resonant charger optimizer.

Coupled-inductor pad model (M = k sqrt(L1 L2)) with frequency-domain
phasor solves for Series-Series (SS) and primary-LCC / secondary-series
compensation, efficiency vs coil misalignment (k), and optimal tuning
capacitance sweeps.  Disclosed textbook circuit model - no EV, no
charger hardware, no SAE J2954 compliance claim.
"""

from .model import (F0, W0, L1, L2, LF, R1, R2, VDC, VS1, mutual,
                    c_ss1, c_ss2, c_lcc_f, c_lcc_p, c_lcc2,
                    solve_ss, solve_lcc, sweep_k, sweep_cap,
                    eff_ss_analytic)

__all__ = ["F0", "W0", "L1", "L2", "LF", "R1", "R2", "VDC", "VS1",
           "mutual", "c_ss1", "c_ss2", "c_lcc_f", "c_lcc_p", "c_lcc2",
           "solve_ss", "solve_lcc", "sweep_k", "sweep_cap",
           "eff_ss_analytic"]
