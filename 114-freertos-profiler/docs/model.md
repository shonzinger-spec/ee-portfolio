# Integration, accounting, and limitations

## Integration

1. In `FreeRTOSConfig.h`, define `PROFILER_INSTANCE` and `PROF_CURRENT_TASK_ID()`, then include `profiler.h`. This defines the two task-switch hooks.
2. Call `prof_init` with a function that reads a free-running 32-bit cycle counter.
3. Create each task, then call `prof_register_task` with its ID, name, lowest stack address and size. The stack must be filled with `0xA5`. FreeRTOS does this itself when its stack checks, trace facility or high-water-mark function are on. Otherwise use static stacks and call `prof_stack_prepare` **before** creating the task. Registration fails if the last 16 bytes are not filled.
4. Call `prof_set_lock` with functions that enter and leave a critical section. Reports and updates use them for short copies. The hooks do not, because FreeRTOS calls them with switching already blocked.
5. Call `prof_remove_task` before a task's stack is freed.

## Accounting

Each hook gives the cycles since the last reading to whatever was running: a registered task, an unregistered one, or the switch itself. Unsigned subtraction allows one counter wrap between readings. Totals are 64-bit. If one task can run longer than one turn of the counter (about 25 s at 168 MHz), call `prof_update` more often than that, for example from a timer. Time of a removed task moves to the unregistered row, so the rows still add up.

`last_cycles` is the last completed run. `max_slice_cycles` also covers the current one.

## Stack use

The stack grows down. The untouched fill value above the last 16 bytes gives the smallest free space. If any of the last 16 bytes has changed, `overflow` is set and stays set.

## Report

`prof_emit_report` queues CSV lines in a ring with one writer and one reader. The reader takes bytes with `prof_uart_pop` and sends them. A line that does not fit is left out whole, and its bytes are added to `dropped`. Only one task may produce reports.

## Limits

- Host tests use an artificial counter and byte arrays. No real FreeRTOS scheduler, cycle counter or UART was used.
- Interrupt time is counted in the task that was interrupted, and the hooks' own time is not subtracted.
- Stack values that happen to equal `0xA5` look untouched. An overflow that skips the last 16 bytes is not seen.
- The ring relies on one-core ordering. Two cores would need memory barriers.
- This is a reference core, not a safety-certified stack monitor.
