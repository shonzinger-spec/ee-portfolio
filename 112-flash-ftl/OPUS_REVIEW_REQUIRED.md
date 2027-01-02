# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The basic idea, writing a new copy before switching to it, was sound. The program around it was not, and has been rewritten. Problems corrected:

- **Storage stopped working for good after 256 writes,** when its log was full. Refused writes still wore out the flash. The log now moves to a second area when one is full, and carries on. A test makes 20,000 writes.
- **Damage could return another block's data without a warning.** Data now has its own checksum, and damaged data is reported instead of returned. A missing log entry is reported when the storage starts.
- **The power cut was not a real one.** The restart kept information that a real restart loses. Wear counts were forgotten, and a half-written log entry was simply overwritten, which real flash cannot do. The chip is now modeled separately: programming only clears bits, and nothing else survives.
- **Power cuts were tried at three chosen points.** They are now tried at every chip operation of a test run (1,344 points, some with a second cut during recovery). The old or the new page always survived.
- **Wear was never evened out unless the caller asked.** It now happens by itself. After 20,000 writes to one block, every physical block had been erased between 2,591 and 2,601 times.
- Seven of ten planted faults passed the tests. The gate now catches twenty-four.

## Remaining limits

- The chip is a simulation in memory. Real flash adds bad blocks, bit errors that need correction, and rules on page order, which are not handled.
- An erase interrupted by a power cut is not counted.
- If the very last log entry is damaged later, it looks the same as one that was never finished. The older version of that block is then returned without a warning.
- Changing one page rewrites its whole block, which is simple but slow.
- The size is fixed at four blocks of eight small pages.
