# Verification checklist

- Strict C11 builds with GCC and Clang under `-Wall -Wextra -Werror -Wconversion -Wshadow -pedantic`.
- Host tests cover safe startup, interlocked start/stop, bubble, leak, pressure range, sensor disagreement, invalid/stale sensor frames, missed-task watchdog, stable reset, and invalid configuration.
- A simulated 31 ms missed-task interval transitions RUN to safe outputs in the next controller call; sensor events sampled at the next 10 ms step shut outputs off in that call.
- AddressSanitizer and UndefinedBehaviorSanitizer pass the host test suite.
- Twenty mutants, each with one safety rule removed, are rejected by a test assertion.

This is host-level functional evidence only. It does not demonstrate a hard real-time or medical-grade shutdown guarantee.
