# Shared memory between cores

## In plain words

**How can one core pass a complete vector to another without overwriting unread work?**

1. Give each writer and reader its own progress counter.
2. Publish a complete vector before allowing the reader to see it.
3. Retry when the ring fills and verify every word after the reader resumes.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#117)** · [Run data](../docs/data/117.json)

[![Shared memory between cores](../docs/motion/117.gif)](https://shonzinger.com/lab/#117)

## Method

A 16-slot ring holds vectors of sixteen 32-bit integers. The head, tail and slot array start on separate 64-byte boundaries. Release and acquire ordering protects both publication of a completed message and reuse of a retired slot. Unsigned subtraction measures outstanding work even when the counters wrap.

The reproducible trace uses a scheduled pause for the first 19 ticks of each 32-tick period. A resumed reader can drain two messages per tick. A second test uses actual POSIX threads, so its scheduling is deliberately kept out of the graph.

## What the test shows

The scheduled run began near the counter wrap point, reached 16 queued messages, blocked 28 write attempts and drained completely. The threaded run checked all 16 words of 100,000 consecutive messages in order and verified an empty ring after joining.

## Run it

From this directory, run `bash run.sh` with Python 3 and a C11 compiler with POSIX threads installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

The model assumes coherent shared memory, lock-free unsigned atomics, one producer and one consumer. An asymmetric multiprocessor with noncoherent caches would also need appropriate memory mappings and explicit cache management.
