# FreeRTOS task profiler core

Portable C profiling core for task execution cycles, stack high-water marks, stack guard damage, and buffered CSV diagnostics. Integrate the `traceTASK_SWITCHED_OUT()` and `traceTASK_SWITCHED_IN()` hooks in FreeRTOS configuration after defining a profiler instance and a current-task-ID macro. Supply a platform cycle reader (for example, a hardware cycle counter) and register each task's stack buffer.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh
```

The host test uses a synthetic cycle counter and stack buffers. It does not prove target-hook latency or FreeRTOS port compatibility. Read [the integration guide and limitations](docs/model.md). **Opus review is required before this is considered verified.**
