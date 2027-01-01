# Design notes

The controller sends one 8-bit byte: START, eight data clocks, a ninth acknowledge clock, and STOP. Both pins are open-drain: the RTL only pulls low or releases. External pull-ups are `tri1` in simulation. `half_period` sets the SCL half period in clocks; values below 8 count as 8.

**Shared clock.** After releasing SCL, a master waits until the line is really high. The high half ends when its own time is up or when another master pulls SCL low first. The low half lasts as long as the slowest master, or a stretching slave, holds it.

**Arbitration.** While SCL is high, a transmitted `1` is compared with SDA. Seeing low means that another master sent `0`. The loser pulses `arb_lost` and releases both lines without a STOP. Masters that send the same byte both finish.

**Busy bus.** Each master follows START and STOP on the wires, whoever sends them. `start` is accepted only when no message is under way and both lines have been high for a half period. After a reset a message may already be under way, so the master waits for a STOP or for `IDLE_CLOCKS` clocks with both lines high. That number must exceed the longest SCL high half of any master on the bus.

**Edges.** SCL and SDA pass through two flip-flops. SDA changes in the middle of the low half.

Yosys synthesizes the design with 61 flip-flops. It warns that its support for open-drain pins is limited.

## Limits

There is no addressing, receive path, repeated START, multi-byte buffer, clock-stretch timeout, or glitch filter. Rise times are ideal. Timing was not analyzed, and no I2C compliance claim is made.
