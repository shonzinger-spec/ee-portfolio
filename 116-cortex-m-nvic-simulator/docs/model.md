# NVIC arbitration model and limitations

## Rules

- A lower number is more urgent. Waiting interrupts are served in order of preemption priority, then subpriority, then vector number.
- Only a strictly more urgent preemption priority interrupts a running handler. Subpriority never does.
- **Entry** takes `entry_cycles`. A more urgent request can take over an entry while more than `late_arrival_cycles` of it remain.
- **Tail-chaining:** when a handler ends and another interrupt may run, that one starts after `tailchain_cycles`.
- **Return** takes `return_cycles`, to the interrupted handler or to the main program. If an interrupt that may run arrives during the return, the return is abandoned and the interrupt starts after `tailchain_cycles`.
- **One pending bit per interrupt:** requests that arrive while one is waiting are merged and served by one run. A request during the interrupt's own handler is served by a second run.
- At one cycle, requests are seen first, then whatever ends at that cycle.

Waiting time runs from the first merged request to the start of the handler. `trace.json` lists every event, every service and what the processor was doing at each moment.

## Checks

The tests compare hand-worked cases, and 1,500 random cases with a second version that counts down one cycle at a time. They also check that every handler gets exactly its cycles and that nothing overlaps.

## Limits

- Priorities are given as separate numbers; the register encoding (AIRCR PRIGROUP) is not simulated.
- Entry, return and tail-chain times are settings. Wait states, floating-point registers, bus conflicts, sleep and caches are left out.
- The late-arrival window and the cost of an abandoned return simplify what the core does.
- Level-triggered sources, interrupt masking, faults and NMI are not modeled.
- The longest wait belongs to the given requests. It is not a guaranteed worst case. Compare with the reference manual and hardware before real-time design use.
