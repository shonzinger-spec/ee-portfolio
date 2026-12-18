# Quad-SPI flash cache

## In plain words

**Why does every fourth sequential word take much longer to read?**

1. Check whether the requested word is already in the cached 16-byte line.
2. On a miss, send the aligned flash address and capture four bits per data clock.
3. Serve the next three words directly until another line displaces the first.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#119)** · [Run data](../docs/data/119.json)

[![Quad-SPI flash cache](../docs/motion/119.gif)](https://shonzinger.com/lab/#119)

## Method

The host holds an aligned byte address and request until READY. A miss sends command 0x6B and a 24-bit address on one lane, waits eight dummy clocks and collects 32 nibbles on four lanes. Each serial clock takes two system cycles. Including request setup, a line fill takes 145 cycles.

The flash fixture validates the outgoing command and address before returning a predictable byte pattern. The graph compares individual latencies with the integer running mean. The final read returns to the first line to test eviction.

## What the test shows

The fixture checked all 33 returned words in big-endian byte order. Nine reads caused a flash transaction and took 145 cycles each. Twenty-four hits took one cycle each. Their combined service time was 1,329 cycles, excluding idle gaps.

## Run it

From this directory, run `bash run.sh` with Python 3 and Icarus Verilog (iverilog and vvp) installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

The read-only interface assumes aligned 32-bit requests and a flash already configured for quad reads. The fixture models a fixed dummy count and omits device startup, programming, erase and pin timing constraints.
