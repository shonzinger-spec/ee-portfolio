# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The droop equations, their signs, the sharing between generators and the published example are correct. Problems corrected:

- **An overload never tripped anything.** The simulation carried on at 47 Hz, 17 Hz and even below zero. The bus now disconnects outside 57 to 63 Hz or 0.80 to 1.20 of rated voltage, and the summary gives the time and reason.
- **A generator held at its limit was not mentioned,** although load is then no longer shared by droop. The summary now names it.
- Missing (NaN) settings and load steps were accepted.
- Eight of ten planted faults passed the tests. The gate now catches twenty.

The published example does not trip, and its time series is unchanged.

## Remaining limits

The whole microgrid is one bus with no line impedances. The trips are instant, with no delay or ride-through curve, and their limits are examples, not grid-code values. Load is not shed and nothing reconnects. The results have not been compared with a detailed simulator or a real microgrid.
