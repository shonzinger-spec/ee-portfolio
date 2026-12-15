# NVIC arbitration model and limitations

## Scheduling semantics

Events are discrete core-cycle arrivals. Lower numeric preemption priority wins; subpriority and vector number break ties among pending requests. An interrupt preempts an active handler only when its preemption priority is strictly higher. Exception entry has configurable cost. A higher-priority arrival during entry can replace the selected vector (late arrival). Pending work after an ISR completes can enter through a shorter tail-chain cost. Otherwise the simulator charges return-to-thread or resume cost. Each ISR has configured execution cycles. The trace records arrivals, late-arrival replacements, handler starts, and handler ends; latency is first handler start minus first arrival for each IRQ source.

The default scenario is illustrative and reports first-service latency, preemption count, tail-chain count, late-arrival count, and completion cycle. It does not model instruction-level execution or the entire architectural state frame.

## Limits

- Priority grouping is supplied as precomputed preemption-priority and subpriority integers; AIRCR PRIGROUP bit encoding is not simulated.
- Entry, return, and tail-chain costs are configured values, not guaranteed Cortex-M cycle constants. Flash wait states, FPU stacking, bus contention, sleep/wake, cache, and implementation-specific timing are omitted.
- Events are retained as explicit arrivals; hardware pending-bit coalescing and level-sensitive source deassertion are not modeled.
- Late-arrival eligibility uses a configured remaining-entry-cycle window and is an abstraction of the core's stacking/vector-fetch behavior.
- No BASEPRI/PRIMASK/FAULTMASK, NMI/fault escalation, priority masking, RTOS critical section, or actual MCU trace comparison is implemented.
- Reported latency is synthetic simulator output, not a worst-case execution-time guarantee. Validate against the selected Cortex-M reference manual and hardware before real-time design use.
