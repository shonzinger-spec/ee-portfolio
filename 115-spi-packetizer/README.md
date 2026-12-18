# SPI packet framing and stream recovery

## In plain words

**How can a receiver find the next valid packet after damaged or missing bytes?**

1. Wrap each payload with delimiters, a sequence number and a checksum.
2. Escape reserved bytes so the payload can contain every possible byte value.
3. Discard malformed frames and resume parsing at the next delimiter.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#115)** · [Run data](../docs/data/115.json)

[![SPI packet framing and stream recovery](../docs/motion/115.gif)](https://shonzinger.com/lab/#115)

## Method

Each 4,096-byte payload passes through a 256-byte transmit ring in chunks. When the ring fills, the model drains 83 bytes before retrying. Byte 0x7E marks frame boundaries. Byte 0x7D quotes a reserved byte by toggling bit 5. The receiver keeps its escape state across chunks.

A valid frame sums to zero modulo 256, including the checksum and sequence number. The next valid sequence reveals how many frames went missing. This explains the delay between corruption and a step in the missing-frame curve.

## What the test shows

Of 60 sequence numbers, two were omitted and five payloads had one flipped bit. The receiver accepted 53 byte-exact payloads and inferred seven gaps in total. It also rejected a dangling escape and an overlong frame, bringing the rejection count to seven including the five corrupt frames.

## Run it

From this directory, run `bash run.sh` with Python 3 and a C11 compiler installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

The test supplies bytes in order with unique sequence numbers. The gap estimator cannot distinguish reordering from wraparound. An additive checksum misses compensating changes. This is a byte-stream model without SPI clock or chip-select timing.
