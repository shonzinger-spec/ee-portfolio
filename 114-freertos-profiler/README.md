# FreeRTOS task profiler core

## In plain words

A small embedded system needs to know which tasks consume processor time and which are running out of stack space. This profiler records task switches, measures elapsed cycles and queues diagnostics so another part of the system can send them later.

**What the tests check**

The host tests exercise a cycle counter wrapping around, intentional damage to a stack guard and a full output buffer. Each case checks a different failure mode in the profiler itself. Target timing still depends on the platform integration.

[View the test log](docs/verification.log)

## Implementation

Portable C profiling core for task execution cycles, stack high-water marks, stack guard damage, and buffered CSV diagnostics. Integrate the `traceTASK_SWITCHED_OUT()` and `traceTASK_SWITCHED_IN()` hooks in FreeRTOS configuration after defining a profiler instance and a current-task-ID macro. Supply a platform cycle reader (for example, a hardware cycle counter) and register each task's stack buffer.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh
```

The host test uses a synthetic cycle counter and stack buffers. It does not prove target-hook latency or FreeRTOS port compatibility. Read [the integration guide and limitations](docs/model.md). **Opus review is required before this is considered verified.**
