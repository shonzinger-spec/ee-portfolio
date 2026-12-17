# FreeRTOS task profiler core

## In plain words

**Which embedded task uses the most processor time or comes closest to exhausting its stack?**

1. The profiler records a cycle count when a task starts running and again when another task takes over.
2. It attributes elapsed cycles to the outgoing task and checks how much stack space remains untouched and whether boundary markers are intact.
3. The report separates processor demand from memory pressure. A rarely scheduled task can still need a large stack during a single call.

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
