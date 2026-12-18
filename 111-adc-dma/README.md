# ADC capture with double-buffered DMA

## In plain words

**What happens to sensor samples when the application stops reading while capture continues?**

1. Alternate between the two halves of a sample buffer.
2. Copy the completed half into a queue before the simulated peripheral reuses it.
3. Count lost packets and check the surviving samples after the application catches up.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#111)** · [Run data](../docs/data/111.json)

[![ADC capture with double-buffered DMA](../docs/motion/111.gif)](https://shonzinger.com/lab/#111)

## Method

An interrupt routine reads enabled half-transfer and transfer-complete flags from a mock register bank. It acknowledges each event and snapshots eight samples with a sequence number. A release store publishes the completed packet. The foreground reader uses an acquire load before copying it out.

Every 40 ticks the reader pauses for 12 ticks, then handles up to two packets per tick. At capacity the interrupt counts and discards a new arrival. The graph shows why losses can still rise on the first tick of recovery. Capture runs before the foreground reader frees space.

## What the test shows

The eight-slot ring delivered 140 of 160 packets and counted 20 drops. Every retained sample matched its sequence and offset. Re-entering the handler after acknowledgment produced no duplicates. The final drain left the queue empty.

## Run it

From this directory, run `bash run.sh` with Python 3 and a C11 compiler installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

The host program models interrupt ordering and register semantics. It does not emulate DMA bus contention, interrupt latency or data-cache maintenance. Porting requires the target’s register map and interrupt-safe atomics.
