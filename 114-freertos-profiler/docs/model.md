# Integration, accounting, and limitations

## Hook integration

This library provides the task-switch trace macros when `PROFILER_INSTANCE` and `PROF_CURRENT_TASK_ID()` are defined before inclusion. Initialize the profiler with a cycle-reader callback and register each task's ID, name, and stack storage. The port glue must read a free-running 32-bit cycle counter. Switch-out uses unsigned subtraction, so one counter wrap between hooks is handled correctly. Accumulated cycles are 64-bit. Hook work is bounded: one clock read and fixed bookkeeping; formatting and UART draining happen outside the switch hook.

`prof_stack_prepare()` fills an allocated stack with a marker and installs a four-byte guard at its low-address end. Stack sampling scans the untouched fill pattern to estimate minimum free bytes and reports damaged guard bytes. Call sampling from a safe diagnostic/task context and pass the exact stack allocation and direction expected by the target port.

`prof_emit_report()` formats CSV into a fixed single-producer/single-consumer byte ring. The consumer drains bytes using `prof_uart_pop()` and sends them through the platform's UART driver. The caller must ensure task/ISR concurrency follows the target's atomicity rules; the C core does not mask interrupts.

## Limits

- Host tests use a synthetic counter and byte arrays. No real FreeRTOS scheduler, target DWT/PMU counter, UART hardware, or RTOS port was exercised.
- Counter resolution, interrupt latency, compiler-generated hook overhead, and clock frequency are platform-dependent. Measure and account for instrumentation overhead on target.
- A 32-bit counter supports wrap-safe intervals only when fewer than 2^32 cycles elapse between switch hooks.
- Stack high-water measurement assumes the stack was marker-filled before task creation and grows toward lower addresses. Static stack allocations and port-specific initialization must be handled correctly.
- The fixed ring may drop output when full; `dropped` counts discarded bytes. Report generation itself is not safe to call concurrently without external serialization.
- This profiler is a reference core, not a safety-certified stack-overflow monitor.
