# State and timing behavior

The capture handler receives a 32-bit microsecond timestamp and input level for each edge. The interval since the previous edge, good or bad, must lie in the configured half-period window and the level must alternate. Any other edge is rejected and restarts the run of good intervals.

| State | Meaning | Leaves when |
|---|---|---|
| `UNQUALIFIED` | Start-up only | three good intervals in a row (healthy), or the timeout passes (broken) |
| `HEALTHY` | Signal confirmed | the timeout passes with no new confirmation (broken) |
| `BROKEN` | Reported | eight good intervals in a row (healthy) |

The timeout runs from initialization, then from the latest edge that completed three good intervals. One well-timed noise pulse therefore does not count as a working loop. The example uses a 500 us half-period, ±100 us tolerance and a 3000 us timeout. The timeout must be at least four of the longest accepted half periods, so that a start-up or a single glitch can be followed by a full confirmation.

Unsigned subtraction handles timer rollover. If an edge interrupt arrives between reading the clock and calling `hvil_poll`, the poll time is slightly older than the edge; that is recognized and ignored. Polls must be far more frequent than the 71-minute rollover, and an edge interrupt must not run part-way through a poll.

## Limits

- Noise that reproduces the signal itself (three or more intervals within the window at least every 3 ms) cannot be told apart from it. Detecting that needs a coded signal.
- Sustained noise on a healthy loop is reported as a break.
- `BROKEN` clears by itself after reconnection. A system that needs a latched fault must latch it outside this module.
- Noise is represented as extra edges in host simulation; this is a timing-filter test, not an electromagnetic compatibility test. Timer setup, interrupt priorities, signal conditioning, contactor response, MCU integration, and safety certification are outside scope.
