"""fiber_link - long-haul single-mode fiber link budget + OSNR/BER model.

Pure physics-textbook simulation (ITU-T G.652-like fiber, EDFA chain,
direct-detection OOK receiver).  No hardware, no measured data, no
compliance claim - every formula is named in its docstring.
"""

from .fiber import Span, SPAN_DEFAULTS
from .edfa import EDFA
from .link import Link, LinkResult
from .ber import ber_from_osnr_db, ber_from_q, ber_curve, q_from_osnr_db

__all__ = ["Span", "SPAN_DEFAULTS", "EDFA", "Link", "LinkResult",
           "ber_from_osnr_db", "ber_from_q", "ber_curve", "q_from_osnr_db"]
