"""EDFA model: gain and ASE noise.

The spontaneous-emission noise power added by one amplifier in the
reference bandwidth B0 is

    P_ase = 2 * n_sp * h * nu * B0 * (G - 1)        [W]

with n_sp = 10^(NF/10) the spontaneous emission factor and the factor 2
for the two polarization modes (standard two-polarization ASE model,
Agrawal, "Fiber-Optic Communication Systems").  Simulated constants.
"""

from __future__ import annotations

from dataclasses import dataclass

H = 6.62607015e-34          # Planck constant [J s]
C = 299792458.0             # speed of light [m/s]
LAMBDA_NM = 1550.0          # operating wavelength
NU = C / (LAMBDA_NM * 1e-9)  # optical frequency [Hz]
B0_HZ = 12.5e9              # OSNR reference bandwidth (0.1 nm at 1550 nm)


@dataclass
class EDFA:
    """One erbium-doped fiber amplifier."""

    gain_db: float          # typically set equal to the preceding span loss
    noise_figure_db: float = 4.5

    @property
    def gain_lin(self) -> float:
        return 10.0 ** (self.gain_db / 10.0)

    @property
    def n_sp(self) -> float:
        """Spontaneous emission factor from the noise figure."""
        return 10.0 ** (self.noise_figure_db / 10.0)

    def ase_power_w(self) -> float:
        """ASE noise power in B0 added by this amplifier [W]."""
        return 2.0 * self.n_sp * H * NU * B0_HZ * (self.gain_lin - 1.0)
