# Opus review required — Prompt 114

The portable profiler core is implemented; independent Opus review is pending. Review hook macro placement, cycle wrap semantics, stack marker/guard interpretation, ring concurrency assumptions, and instrumentation overhead. The project was host-tested only; verify target FreeRTOS port integration and cycle-counter access before marking it verified for deployment.
