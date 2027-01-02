# BCH(15,7) two-error-correcting decoder

## In plain words

**How can a receiver reconstruct a short message after two bits flip?**

1. The encoder expands seven information bits into a 15-bit word by adding redundant checks.
2. The receiver calculates check values from the received word and uses their pattern to locate and correct up to two flipped positions.
3. The test compares the repaired word with the original. Beyond the correction limit, a passing check alone cannot guarantee the original message was recovered: 40% of all three-bit errors give a wrong message without a warning.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#110)** · [View the testbench script](scripts/waveform.sh)

[![BCH error correction · Signal · Time (ns)](../docs/motion/110.gif)](https://shonzinger-spec.github.io/ee-portfolio/#110)

**Reading the results**

Choose a received word and compare it with the corrected word at the same point. The syndrome signals show the evidence used to locate errors. The correction guarantee covers up to two bit errors per codeword.

## Implementation

Synthesizable combinational Verilog for a primitive narrow-sense binary BCH(15,7) code over GF(16), using primitive polynomial x⁴+x+1 and generator polynomial x⁸+x⁷+x⁶+x⁴+1. The decoder computes four syndromes, solves the t=2 Berlekamp–Massey recurrence, performs a 15-position Chien search, flips located bits, and reports a residual-syndrome failure flag. A separate module encodes messages.

```bash
sh scripts/run_tests.sh
bash tests/negative_gate.sh   # breaks 16 rules one at a time
```

The testbench checks the encoder for all 128 messages, then decodes every possible 15-bit word and compares it with the nearest codeword. Of the 32,768 words, 15,488 are at most two errors away from a codeword and are repaired. The other 17,280 are reported as beyond repair. A full run takes one to two minutes. This is a small block-code demonstration, not a flash-controller datapath or production ECC IP. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
