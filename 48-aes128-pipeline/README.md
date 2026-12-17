# Pipelined AES-128 encryption core

## In plain words

This hardware design divides AES block encryption into registered rounds. A block advances through the rounds over several clock cycles, while later blocks can enter behind it. The testbench checks when encrypted blocks become available and whether their values match reference vectors.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#48)** · [View the testbench script](scripts/waveform.sh)

[![AES-128 pipeline · Signal · Time (ns)](../docs/motion/48.gif)](https://shonzinger-spec.github.io/ee-portfolio/#48)

**Reading the results**

Follow `in_valid` through `valid_pipe` to `out_valid`. A gap in the input stream should reappear at the output after the pipeline delay. This separates the wait for the first result from the rate at which subsequent results arrive.

## Implementation

Synthesizable Verilog RTL for a 10-round AES-128 block encryptor with explicit SubBytes, ShiftRows, MixColumns, AddRoundKey, and key-expansion modules. Ten registered rounds follow the initial AddRoundKey, allowing one block per clock after pipeline fill. The Icarus testbench uses four NIST SP 800-38A known-answer vectors and checks back-to-back throughput.

Run `./scripts/run_tests.sh` and `./tests/negative_gate.sh`. See `docs/design.md` for scope. This educational implementation is not side-channel hardened or synthesis/timing verified and must not be treated as a vetted cryptographic product.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
