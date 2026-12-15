"""upsrel - CTMC Markov reliability model of an N+2 redundant UPS
(Tier IV-style critical power path).

States k = 0..M failed modules (M = N+2).  Failure rate from state k is
(M-k)*lambda (each working module fails independently), repair rate is mu
(one repair crew).  The system fails when fewer than N modules work,
i.e. k >= 3.  Steady state solved exactly from pi Q = 0; the probability
mass on k >= 3 is the exact probability of complete power failure.
Battery autonomy vs utility blackouts handled separately.

Empirical-style MTBF/MTTR values are disclosed illustrative data - no
real reliability database, no Tier classification claim.
"""

from .empirical import EMPIRICAL
from .model import (Params, build_Q, steady_state, p_down,
                    closed_form_p_down, blackout_exceed_prob,
                    single_module_unavailability)

__all__ = ["EMPIRICAL", "Params", "build_Q", "steady_state", "p_down",
           "closed_form_p_down", "blackout_exceed_prob",
           "single_module_unavailability"]
