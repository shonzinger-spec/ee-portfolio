# Verification plan

- Check 12-bit ADC conversion, range rejection, and stuck-bit injection/self-test for both stuck values.
- Verify 1oo2 behavior with only one channel above the threshold, trip latching, and manual reset preconditions.
- Verify persistent disagreement trips at the configured sample count, while a transient does not.
- Verify an invalid ADC code and startup bit diagnostic trip the output.
- Run scenario CLI, parse all CSV/JSON outputs, and inspect plot signatures.
- Mutate the high-pressure comparator in an isolated copy and confirm voting tests fail.

These checks establish only conformance to the synthetic logic specification; they are not functional-safety verification or certification.
