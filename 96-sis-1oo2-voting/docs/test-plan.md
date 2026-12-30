# Verification plan

- Check current scaling, conversion, range rejection, and the self-test for every bit stuck at zero and at one.
- Verify that the logic powers up tripped and that clean self-tests do not block the reset.
- Verify that either channel alone trips at the threshold, in both directions, and that the trip latches.
- Verify that a reset needs a new press and is refused for high pressure on either channel, disagreement, loop faults, invalid codes and self-test faults.
- Verify disagreement that is persistent, that comes and goes, and that is too rare to trip.
- Verify that unusable configurations are rejected.
- Run the example scenarios and check trip samples, reasons, resets, CSV lengths and plot signatures.
- Break nineteen rules one at a time in an isolated copy and require a test to fail each time.

These checks establish only conformance to the synthetic logic specification; they are not functional-safety verification or certification.
