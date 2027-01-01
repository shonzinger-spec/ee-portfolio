# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The byte format, START, STOP, acknowledge and same-speed arbitration are correct. Problems corrected:

- **Controllers at different speeds broke the bus.** The slower one missed bits, both reported success, and the bus carried an extra garbled byte. All controllers now share one clock, as I2C requires: the first to end the high half ends it for all, and the last to end the low half does the same.
- **A controller could start in the middle of another's message.** It only checked that both lines were high at that moment, and cut in at 66 of 168 start times tested. It now follows every message on the bus and waits for its STOP and a gap.
- **A controller restarted during a message did not know about it.** It now waits for a STOP, or for the bus to be idle for 5,000 clocks.
- **The data line changed at the same instant as the clock line,** which real devices could read as START or STOP. Data now changes in the middle of the low half.
- The two bus lines were used without synchronizers. They now pass through two flip-flops.
- The acknowledge in the old test was produced by looking inside the controller. A separate slave now watches only the two wires and decodes what was really sent.
- Seven of ten planted faults passed the tests. The gate now catches seventeen.

**Use changed slightly.** Hold `start` until `busy` rises. A half period below 8 clocks is raised to 8. There is a new `bus_busy` output.

## Remaining limits

The controller sends one byte per message. It has no receive mode, addressing, or repeated START. If a device holds the clock line low forever, the controller waits forever. `IDLE_CLOCKS` must be longer than the longest high half of any controller on the bus. Slow rising edges, noise and electrical limits are not modeled. No hardware was tested.
