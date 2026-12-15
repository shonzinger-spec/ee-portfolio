# Prompt 116 acceptance checklist

- [x] Multiple asynchronous interrupt arrivals with preemption priority, subpriority, and vector tie-break.
- [x] Strictly higher preemption group can preempt an active handler; equal group cannot.
- [x] Configurable exception entry/return and tail-chain overhead.
- [x] Late-arrival replacement during exception entry.
- [x] Per-IRQ first-service latency and event trace plus timeline plot.
- [x] Tests cover preemption, equal-group ordering, late arrival/tail chaining, and invalid events.
- [x] Equal-priority preemption mutant is caught.
- [ ] Independent Opus review of modeled ordering and late-arrival approximation.
- [ ] Validate cycle counts against a concrete Cortex-M reference manual and hardware trace before timing claims.
