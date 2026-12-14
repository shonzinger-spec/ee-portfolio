"""photonics - behavioral model of a silicon MZI electro-optic modulator.

Carrier-plasma dispersion (Soref & Bennett) drives the phase shifter;
a first-order carrier-lifetime low-pass gives the dynamic RF response;
the MZI transfer, modulation depth, insertion loss and chirp factor are
evaluated from the field model.  Simulated, physics-textbook model.
"""

from .plasma import delta_alpha_cm, delta_n, henry_factor
from .mzi import MZI, modulation_depth, chirp_factor

__all__ = ["MZI", "chirp_factor", "delta_alpha_cm", "delta_n",
           "henry_factor", "modulation_depth"]
