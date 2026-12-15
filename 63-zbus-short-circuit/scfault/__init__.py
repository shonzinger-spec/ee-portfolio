"""scfault - Zbus short-circuit matrix analysis for a 480 V data-center
radial network (utility -> LV transformer -> main bus -> cable -> PDU).

Builds positive/negative/zero sequence bus impedance matrices by Ybus
inversion, computes 3-phase and line-to-ground symmetrical fault
currents and the asymmetrical peak, and checks installed breaker AIC
ratings against the fault levels.

Disclosed textbook method in the style of IEC 60909 / IEEE 1584
(c-voltage factor, sequence networks, kappa factor) - SIMULATED; no
IEEE/IEC compliance claim, no real installation was analyzed.
"""

from .network import (NETWORK, UN, C_MAX, build_sequence_zbus, bus_names,
                      cable_impedance, source_impedance, xfmr_impedance)
from .fault import (three_phase, slg, peak_asym, rx_ratio, evaluate_breakers)

__all__ = ["NETWORK", "UN", "C_MAX", "build_sequence_zbus", "bus_names",
           "cable_impedance", "source_impedance", "xfmr_impedance",
           "three_phase", "slg", "peak_asym", "rx_ratio",
           "evaluate_breakers"]
