# State and timing behavior

The capture handler receives a 32-bit microsecond timestamp and input level for each edge. Unsigned timestamp subtraction handles timer rollover. The monitor checks each capture against the preceding raw capture (not just the preceding accepted one): its interval must lie in the configured half-period window and its level must alternate. Rejected edges reset qualification and do not refresh the separate valid-edge watchdog, so a dense EMI burst cannot have every fifth transition masquerade as a valid pulse.

After an anchor edge, three valid alternating transitions qualify the signal as healthy. If elapsed time since the last accepted edge exceeds the configured timeout, a healthy signal moves to `BROKEN`, the debounce streak is cleared, and the anchor is dropped. A reconnection must qualify again before the state returns to healthy. The example uses a 500 us half-period, ±100 us tolerance, and 3000 us timeout; the test checks the first poll after expiry at 3001 us, below 10 ms.

EMI is represented as short-period alternating transitions in host simulation; this is a timing-filter test, not an electromagnetic compatibility test. Hardware timer setup, interrupt priorities, signal conditioning, fail-safe contactor response, code generation/MCU integration, and safety certification are outside scope.
