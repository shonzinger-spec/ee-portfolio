# Prompt 114 acceptance checklist

- [x] Bounded task-switch hooks accumulate cycles with wrap-safe 32-bit deltas.
- [x] Stack fill watermark and guard detect low-water usage and overflow marker damage.
- [x] Fixed memory UART-style ring emits CSV diagnostics and counts dropped bytes.
- [x] Strict C11 tests cover cycle wrap, stack usage, overflow, CSV output, and full-ring behavior.
- [x] Isolated cycle-accounting mutant is detected.
- [ ] Independent Opus review of FreeRTOS hook placement, stack direction/guard semantics, ISR safety, and overhead.
- [ ] Integrate and measure on a concrete MCU/FreeRTOS port before target-performance claims.
