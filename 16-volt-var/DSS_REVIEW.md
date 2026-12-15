# OpenDSS review and execution record

Review date: 2026-12-12.

## Findings addressed

- The runner previously treated `Circuit.AllBusMagPu()` as one scalar per bus. It is node-based and can contain multiple phase values. The runner now activates each bus and reads phase magnitudes from `Bus.puVmagAngle()`.
- The regulator control is declared after its transformer and senses winding 2, the feeder-side winding.
- Inverter reactive power is clipped to the apparent-power capability circle before being written to the PV system.

## Execution completed

Installed OpenDSSDirect 0.9.4 (DSS Python 0.15.7 backend) and executed `python3 run_opendss.py`. The DSS deck parsed and solved for 24 hourly operating points; observed bus-voltage extrema were 0.9785 pu and 1.0028 pu. The integration test repeats the actual engine run. These values are simulator outputs and do not establish standards compliance or general feeder performance.
