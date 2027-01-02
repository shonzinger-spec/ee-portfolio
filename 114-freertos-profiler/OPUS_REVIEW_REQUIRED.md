# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Counting cycles across a counter wrap was correct. Problems corrected:

- **Healthy tasks were reported as overflowing.** With its own stack checks on, FreeRTOS fills a new task's stack itself, which erased the profiler's guard. The guard now uses the same fill value, so it works either way.
- **A task that never pauses showed no processor time.** Time was added only when a task stopped. The report now includes the task that is running, however long it runs, if `prof_update` is called now and then.
- **A very long task name made the report read past its buffer.** Names are now cut at 31 characters. Commas and quotes are replaced, because they would break the table.
- **Reports were cut off in the middle of a line when the buffer was full,** and the returned size was too large. A line is now queued whole or not at all.
- Time in unregistered tasks disappeared. It now has its own row, and so has the time between tasks. All rows add up.
- The overflow alarm could switch itself off again. It now stays on.
- A stack that is not filled, and so cannot be measured, was accepted.
- A task could not be removed, so a deleted task's memory would still have been read.
- Nothing protected the counts from a task switch during a report. A lock can now be supplied.
- The FreeRTOS hook macros were never compiled. The tests now use them.
- Nine of ten planted faults passed the tests. The gate now catches twenty-four.

## Remaining limits

Everything was tested on a computer, not with FreeRTOS on a microcontroller. The FreeRTOS fill step was imitated. Time in interrupts counts towards the task they interrupt. The profiler's own time is not subtracted. Stack use is only noticed where a value other than the fill value was written, and an overflow that jumps over the last 16 bytes is missed.
