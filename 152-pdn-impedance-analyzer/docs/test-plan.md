# Test plan

- Verify series RLC magnitude is ESR at the ideal self-resonant frequency.
- Verify identical branches in parallel halve complex impedance.
- Check the bundled network sweeps through exactly 1 GHz and reports prominent anti-resonance candidates with finite values.
- Reject invalid capacitor values and a network sweep beyond the stated 1 GHz limit.
- Verify duplicate capacitor count scales parallel admittance in the expected direction.
- `tests/negative_gate.sh` intentionally replaces admittance summation with impedance summation in an isolated temporary copy and confirms the tests fail.
