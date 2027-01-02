# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The order in which waiting interrupts are served was correct. Problems corrected:

- **The worst waiting time was wrong.** Only the first request of each interrupt was measured. The example reported 37 cycles, while the second UART request waited 89. Every request is now measured, and the corrected worst wait is 91.
- **Requests that wait together were served once each.** A real chip has one pending bit per interrupt, so it serves them once in total. The simulator now does the same and counts how many were merged.
- **Going straight from one handler to the next took one cycle less than set.** That is why 89 became 91 and later events moved by one or two cycles.
- **A return could not be cut short.** A new interrupt had to wait for it to finish. Cortex-M3 and M4 processors abandon it, and now the simulator does too.
- Handlers without length, negative priorities and fractions of cycles were accepted. A fraction made the program run until its cycle limit.
- The picture showed only dots. It now shows waiting, entering, running and returning.
- All ten planted faults passed the tests. The gate now catches twenty.

The program now jumps from event to event. In 1,500 random cases it gives exactly the same result as a separately written cycle-by-cycle version in the tests.

## Remaining limits

The rules follow published descriptions of Cortex-M3 and M4. Nothing has been compared with a real chip. The cycle counts for entry, return and tail-chaining are settings, and real values depend on memory speed and the floating-point unit. Masking of interrupts, faults and level-triggered sources is not modeled. The longest wait applies to the given requests only and is not a guaranteed worst case.
