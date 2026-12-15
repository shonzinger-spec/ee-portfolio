# Translation layer model and limits

## Write/recovery sequence

A logical page update selects an unmapped physical block with the lowest erase count, erases it, copies the other pages from the old logical block, programs the replacement page, then appends a metadata record. The mapping changes only when the record's committed marker is written last. The journal record contains magic, monotonically increasing sequence, logical and physical block identifiers, and CRC32 over its metadata fields. On recovery, only records with valid magic, range, CRC, and committed marker are considered; the newest committed sequence per logical block wins. A torn record or interrupted data copy leaves the previous committed map active.

Static wear leveling can move the coldest mapped logical block to the highest-wear free physical block when the configured erase-count gap is met. Dynamic writes use the least-erased free block. The host simulator exposes erase counts so tests can verify these policies.

## Limits

- Geometry is fixed at compile time: four logical blocks, eight physical blocks, eight pages per block, and 32 bytes per page.
- Flash data and journal are arrays in process RAM. Power interruption is injected at modeled stages; the project does not drive actual NOR/NAND commands, ECC, bad-block tables, DMA, or cache maintenance.
- Journal compaction/rotation is not implemented; exhaustion returns `FTL_JOURNAL_FULL` rather than erasing active metadata.
- NAND program-order, partial-page limits, OOB/ECC layout, read disturb, retention, and erase failures are not modeled.
- A production design needs atomic journal-slot programming guarantees from the target device, redundant metadata areas, wear-aware journal compaction, bad-block handling, and hardware power-cut testing.
- No throughput, endurance lifetime, or product-safety claim is made.
