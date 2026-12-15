# Optimization model

For each vehicle and hour, non-negative charging power `c` and export power `d` are decision variables. Energy evolves as `E[t+1] = E[t] + eta_charge*c[t]*dt - d[t]*dt/eta_discharge`. Each vehicle's energy is bounded by the configured SOC window; charging and discharge are zero outside its connection interval. Departure energy must meet its target. A daily terminal-energy-throughput budget limits the sum of `c+d` times the interval length.

The fleet-wide sums obey import and export caps at each hour. The linear objective maximizes day-ahead market margin `price*(d-c)*dt` minus an explicit throughput-cost proxy. The comparator charges each EV at the earliest available hour while respecting the import limit, power limit, SOC target and health budget. Infeasible requests return solver status and message instead of silently fabricating a schedule.

Prices are constrained to be non-negative so the continuous LP has no incentive for artificial simultaneous charging and discharging. The fleet, price vector and capacity values are synthetic. No battery aging curve, cell electrochemistry, distribution network power flow or real tariff is represented.
