# Ethernet priority queues

## In plain words

**When a bulk transfer fills a queue, how quickly can a voice packet get through?**

1. Read synthetic Ethernet and IPv4 headers and check their declared lengths.
2. Separate marked UDP traffic from ordinary UDP and TCP traffic.
3. Serve the priority queue first and require byte credits for bulk frames.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#219)** · [Run data](../docs/data/219.json)

[![Ethernet priority queues](../docs/motion/219.gif)](https://shonzinger.com/lab/#219)

## Method

The parser accepts one optional VLAN tag and rejects fragments, short headers and inconsistent transport lengths. It masks the IPv4 traffic-class byte to isolate the six DSCP bits. UDP with codepoint 46 enters the voice queue. Each class has a 32-slot single-producer, single-consumer descriptor ring with C11 acquire/release ordering.

Each tick adds 384 bytes to a bulk token bucket capped at 1,536 bytes. At most one frame leaves per tick. Three voice frames arrive every eight ticks through tick 96 while one bulk frame arrives per tick for the first 80 ticks. The graph samples the queues after service, which is why three new voice frames first appear as two.

## What the test shows

All 39 priority frames and 62 bulk frames were served in order within their class. The full bulk queue dropped 18 arrivals. The test checked priority at every dispatch, verified the cumulative byte budget, rejected truncated fixtures and drained both queues.

## Run it

From this directory, run `bash run.sh` with Python 3 and a C11 compiler installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

The host model schedules descriptors and assumes trusted markings. It skips checksums, payload forwarding and physical link timing. Strict priority can starve bulk traffic under sustained priority load. There is no throughput measurement.
