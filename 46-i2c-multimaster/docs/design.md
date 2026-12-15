# Design notes

The controller sends one 8-bit payload byte on an already-selected bus and generates START, the eight data clocks, a ninth ACK/NACK clock, and STOP. Both pins are true open-drain outputs: RTL only pulls low or releases to high impedance. External pull-ups are represented by `tri1` in simulation. `half_period` sets a programmable minimum number of system-clock cycles per SCL half phase.

When a master releases SCL, it waits until the resolved bus is high before advancing its high period, allowing clock synchronization and basic clock stretching. During each data high phase, a transmitted `1` is compared with the resolved SDA line. Seeing low means another master sent dominant `0`; the loser pulses `arb_lost`, abandons its byte without STOP, and releases both lines. START/STOP monitor outputs report SDA transitions while SCL is high. ACK is sampled on the ninth high phase.

This block is not a full I²C controller: it has no addressing, RX path, repeated START, multi-byte FIFO, bus-free timing configuration, timeout/recovery, filtering, or programmable bit order. Its testbench uses ideal pullups and a simple ACK driver. No FPGA synthesis/timing analysis, electrical rise-time model, or I²C compliance claim is included.

## Opus review required

Check open-drain semantics, SCL synchronization, arbitration sample timing, loss behavior (must not STOP), ACK phase, START/STOP detection, and reset/restart handling. Confirm the two-master simulation actually makes only the dominant master complete.
