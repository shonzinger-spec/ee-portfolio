# Project 12 — Classical CAN bus traffic simulator (simulated, open source)

## In plain words

**Which vehicle message gets through when two controllers transmit together?**

1. Each simulated controller schedules messages on a shared bus. When transmissions overlap, both send the identifying bits while listening to the line.
2. At the first difference, a controller sending a recessive bit sees the dominant bit and yields. It retries after the winning frame finishes.
3. Compare the scheduled and actual transmission times. A low-priority message can wait through several frames even when its own transmission is short.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#12)** · [View the plotting code](scripts/plot_results.py)

[![CAN arbitration · Engine speed · Time (ms)](../docs/motion/12.gif)](https://shonzinger-spec.github.io/ee-portfolio/#12)

**Reading the results**

The speed trace steps from 1,800 to 1,890 rpm as engine messages arrive. The bus timeline below zooms in on the first contention. All three controllers release a frame at 0 ms, and the engine frame has to wait about 0.17 ms for the brake frame to finish.

## Implementation

An event-driven software model of periodic vehicle ECUs sharing a classical CAN bus. It encodes standard and extended identifiers, applies dominant-zero arbitration, calculates CRC-15/CAN, stuffs bit sequences, and reports frame timing, arbitration losers and injected error labels. Frame times come from the stuffed bit count and the bit rate, with a three-bit intermission between frames. A frame that loses arbitration contends again until it is sent. Payload bytes can be decoded into named engineering signals by the example application.

Run `python3 -m pytest -q`, `python3 main.py`, and `python3 validate.py`.

The model is a teaching simulator, not a certified CAN controller or a complete ISO 11898 implementation. It abstracts physical propagation, ACK participation, remote frames, error and overload flags, retransmission after an error, bus-off recovery, bit timing segments, and sampling points. Injected errors are annotations for validation rather than a full protocol error-state machine. No hardware was built, and no protocol-conformance claim is made. The tests decode every field with a separate destuffing routine and check the CRC by polynomial division. See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Can bus timeline](docs/img/can_bus_timeline.png)
