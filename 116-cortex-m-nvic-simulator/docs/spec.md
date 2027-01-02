# Acceptance checklist

- [x] Interrupt requests with preemption priority, subpriority and vector order.
- [x] Only a more urgent preemption priority interrupts a running handler.
- [x] Settings for entry, return and tail-chain time, used exactly.
- [x] Late arrivals, abandoned returns and merged requests.
- [x] Waiting time of every request, with a trace and a timeline.
- [x] Same results as an independent cycle-by-cycle version.
- [x] Twenty planted faults are caught by the tests.
- [ ] Comparison with a real Cortex-M chip before timing claims.
