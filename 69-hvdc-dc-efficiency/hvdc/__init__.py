"""hvdc - 48 V vs 380 V DC data-center power-distribution efficiency model.

Parametric energy balance: DC bus line losses (two conductors,
P = 2 I^2 rho L / A over copper cross-section A) plus conversion-stage
efficiencies from grid AC to the server VRM input, annualized over
8760 h.  Compares a 380 V HVDC architecture against a 48 V LV DC plant
and a traditional multi-stage AC-DC chain.

Disclosed simulation model - no data center was measured, no efficiency
claim for any real product.
"""

from .model import (ARCHITECTURES, RHO_CU, HOURS_YEAR, bus_current,
                    conductor_resistance, line_loss, conversion_loss,
                    total_annual_waste, waste_matrix, efficiency_chain)

__all__ = ["ARCHITECTURES", "RHO_CU", "HOURS_YEAR", "bus_current",
           "conductor_resistance", "line_loss", "conversion_loss",
           "total_annual_waste", "waste_matrix", "efficiency_chain"]
