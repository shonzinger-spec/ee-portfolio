# March C− memory self-test controller

## In plain words

**How can a circuit find a damaged memory bit even when a simple write and read looks fine?**

1. Fill every word with zeros.
2. Read and invert words in both address directions to expose interactions.
3. Latch the first unexpected address and finish the sweep.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#107)** · [Run data](../docs/data/107.json)

[![March C− memory self-test controller](../docs/motion/107.gif)](https://shonzinger.com/lab/#107)

## Method

The finite-state machine drives a 32-word, eight-bit memory. A zero fill precedes ascending read-zero/write-one and read-one/write-zero passes. The same two passes run in descending order. A final ascending read verifies the zeros. Each word takes ten operations across the six phases.

The testbench can hold a bit low, block its rising transition or force a bit in the next word high when the aggressor receives ones. The plotted coupling trial shows the address count reversing. The failure flag is scaled to 31 to make its rising edge visible on the same axis.

## What the test shows

All 40 seeded trials finished in 320 operations each. Ten clean memories passed. Ten trials of each injected fault type raised the flag and recorded the expected first mismatch. The coupling case identifies the disturbed neighbor.

## Run it

From this directory, run `bash run.sh` with Python 3 and Icarus Verilog (iverilog and vvp) installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

The pattern overwrites memory. This simulation assumes an immediate read port. A real DRAM controller would require transaction handshakes, latency handling and refresh scheduling. These selected faults do not measure fabrication yield.
