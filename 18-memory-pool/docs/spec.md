# Project spec

Implement a static fixed-block C allocator with a deterministic free-list fast path, aligned payloads, guard/state checks, O(1) allocation/free, validation, and utilization counters. Deliver portable host-side C11 code, lifecycle tests, an isolated mutant gate, run logs, clear constraints, and a pending Opus review handoff. Excludes variable-size allocation, heap fallback, certification, and target-specific RTOS integration.
