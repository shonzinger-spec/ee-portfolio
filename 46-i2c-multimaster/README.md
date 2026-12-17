# Multi-master I2C byte transmitter

## In plain words

**What happens when two devices try to control the same pair of wires?**

1. Each transmitter can pull the shared data line low or release it. A released line rises only if nobody else holds it low.
2. While sending a byte, each controller checks the actual line during the clock’s high phase.
3. A controller that releases the line but reads zero knows another device has won. It stops transmitting so the winning byte can finish.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#46)** · [View the testbench script](scripts/waveform.sh)

[![I²C multi-master arbitration · Signal · Time (ns)](../docs/motion/46.gif)](https://shonzinger-spec.github.io/ee-portfolio/#46)

**Reading the results**

Inspect the shared clock and data signals around the first disagreement. Then select `lost_a` and compare it with `done_b`. The timing diagram shows how the winning controller finishes the transfer after the other backs off.

## Implementation

Synthesizable Verilog for a programmable-rate, open-drain I²C master byte transmitter. It generates START and STOP, shifts eight data bits, samples ACK/NACK, waits for a released SCL to actually rise (clock synchronization/stretching), and loses arbitration when it releases SDA for a `1` but observes another master pull the bus low. A losing master releases both lines immediately and does not generate STOP, allowing the winner's packet to continue.

Run `./scripts/run_tests.sh` with Icarus Verilog. RTL and testbench scope are described in `docs/design.md`. This is a small educational controller; it is not a complete I²C peripheral with address/command sequencing, repeated START, receive mode, multi-byte buffering, or verified timing closure.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
