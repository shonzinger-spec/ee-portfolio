# Pipelined AES-128 encryption core

## In plain words

**How can an encryption circuit process several blocks at once?**

1. The hardware accepts a block and key, then carries the intermediate values through a sequence of AES rounds.
2. Each pipeline stage performs part of the transformation while earlier stages start work on later blocks. A validity signal travels alongside the data.
3. Match each output to the input accepted several clocks earlier. The delay for one block and the interval between consecutive results measure different things.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#48)** · [View the testbench script](scripts/waveform.sh)

[![AES-128 pipeline · Signal · Time (ns)](../docs/motion/48.gif)](https://shonzinger-spec.github.io/ee-portfolio/#48)

**Reading the results**

Follow `in_valid` through `valid_pipe` to `out_valid`. A gap in the input stream should reappear at the output after the pipeline delay. This separates the wait for the first result from the rate at which subsequent results arrive.

## Implementation

Synthesizable Verilog RTL for a 10-round AES-128 block encryptor with explicit SubBytes, ShiftRows, MixColumns, AddRoundKey, and key-expansion modules. Ten registered rounds follow the initial AddRoundKey, allowing one block per clock after pipeline fill. The Icarus testbench uses four NIST SP 800-38A known-answer vectors and the FIPS 197 example, and checks back-to-back throughput. A second test sends 2,000 random keys and blocks, with gaps, and compares the results with a separate AES-128.

Run `./scripts/run_tests.sh` (Icarus Verilog and Python 3). `bash tests/negative_gate.sh` breaks eighteen rules one at a time and requires a check to fail for each. See `docs/design.md` for scope. This educational implementation is not side-channel hardened or timing verified and must not be treated as a vetted cryptographic product. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
