# FreeRTOS task profiler core

## In plain words

**Which embedded task uses the most processor time or comes closest to exhausting its stack?**

1. The profiler records a cycle count when a task starts running and again when another task takes over.
2. It attributes elapsed cycles to the task that was running and checks how much stack space was never touched and whether the last 16 bytes are intact.
3. The report separates processor demand from memory pressure. It includes the task that is running now, time in unknown tasks and time between tasks. A rarely scheduled task can still need a large stack during a single call.

**What the tests check**

The host tests exercise a cycle counter wrapping around, a task that never pauses, a stack filled again by FreeRTOS, intentional damage to every guard byte and a full output buffer. Each case checks a different failure mode in the profiler itself. Target timing still depends on the platform integration.

[View the test log](docs/verification.log)

## Implementation

Portable C profiling core for task execution cycles, stack high-water marks, stack guard damage, and buffered CSV diagnostics. Integrate the `traceTASK_SWITCHED_OUT()` and `traceTASK_SWITCHED_IN()` hooks in FreeRTOS configuration after defining a profiler instance and a current-task-ID macro. Supply a platform cycle reader (for example, a hardware cycle counter) and register each task after creating it.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh   # breaks 24 rules one at a time
```

A report looks like this:

```
task,id,total_cycles,share_percent,last_cycles,max_slice_cycles,min_stack_free,overflow
a,1,500,83.3,100,400,240,0
b,2,58,9.6,50,50,240,0
(unregistered),,30,5.0,,,,
(switching),,12,2.0,,,,
```

The host test uses a synthetic cycle counter and stack buffers. It does not prove target-hook latency or FreeRTOS port compatibility. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
