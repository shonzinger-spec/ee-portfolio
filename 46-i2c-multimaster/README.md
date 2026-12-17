# Multi-master I2C byte transmitter

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#46)**

[![I²C multi-master arbitration · Signal · Time (ns)](../docs/motion/46.gif)](https://shonzinger-spec.github.io/ee-portfolio/#46)

Synthesizable Verilog for a programmable-rate, open-drain I²C master byte transmitter. It generates START and STOP, shifts eight data bits, samples ACK/NACK, waits for a released SCL to actually rise (clock synchronization/stretching), and loses arbitration when it releases SDA for a `1` but observes another master pull the bus low. A losing master releases both lines immediately and does not generate STOP, allowing the winner's packet to continue.

Run `./scripts/run_tests.sh` with Icarus Verilog. RTL and testbench scope are described in `docs/design.md`. This is a small educational controller; it is not a complete I²C peripheral with address/command sequencing, repeated START, receive mode, multi-byte buffering, or verified timing closure.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
