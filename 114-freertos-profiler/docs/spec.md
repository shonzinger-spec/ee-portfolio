# Acceptance checklist

- [x] Task-switch hooks with a fixed amount of work; cycles are right across counter wraps.
- [x] The running task, unregistered tasks and switching time are in the report, and the rows add up.
- [x] Runs longer than one turn of the counter are measured.
- [x] Stack use and overflow are right with stacks filled by FreeRTOS or by the profiler.
- [x] Whole CSV lines only, with a count of what did not fit.
- [x] Strict C11, AddressSanitizer and UndefinedBehaviorSanitizer runs.
- [x] Twenty-four planted faults are caught by the tests.
- [ ] Integration and measurement on a real microcontroller with FreeRTOS.
