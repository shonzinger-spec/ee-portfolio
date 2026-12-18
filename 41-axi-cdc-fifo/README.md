# Dual-clock AXI stream FIFO

## In plain words

**How can a fast producer send packets to a slower receiver that periodically stops reading?**

1. Store the byte and its end-of-packet marker together.
2. Pass each side a delayed view of the other side’s progress.
3. Stop accepting data at capacity and hold the output steady during pauses.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#41)** · [Run data](../docs/data/41.json)

[![Dual-clock AXI stream FIFO](../docs/motion/41.gif)](https://shonzinger.com/lab/#41)

## Method

An eight-entry dual-port memory uses an extra pointer bit to distinguish empty from full after wraparound. Each local pointer advances only on a ready/valid transfer. Its registered Gray encoding crosses two synchronizer stages before conversion back to binary in the opposite clock domain.

The receiver prefetches a word into a register and retains ownership of the memory slot until the transfer completes. That keeps the byte and TLAST stable if READY drops. The trace compares the testbench’s exact occupancy with the reader’s estimate. Watch the estimate lag as new writes propagate.

## What the test shows

With 6 ns write and 10 ns read clocks, the queue reached eight beats and drained to zero. The checker verified all 128 bytes in order, TLAST every seventh byte, output stability while stalled and the near-full indication under backpressure.

## Run it

From this directory, run `bash run.sh` with Python 3 and Icarus Verilog (iverilog and vvp) installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

This is a byte-stream subset. Both domains must reset together with locally synchronized release. RTL simulation cannot establish metastability margins, physical routing skew or suitability of an inferred memory on a particular device.
