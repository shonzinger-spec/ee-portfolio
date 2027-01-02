# Translation layer model and limits

## The chip

`flash_t` holds what survives a power cut: eight data blocks and two log areas of 64 entries. Programming can only clear bits; only erasing a whole block or log area sets them again. The supply can fail halfway through any operation, and everything after that fails until `ftl_mount`. `ftl_t` holds the working tables. All of it is rebuilt from the flash.

## Write and recovery

A page write picks the free physical block with the fewest erases, erases it, copies the other pages and adds the new one. Then it appends a log entry with a sequence number, both block numbers, the erase count, the checksum of the block's data and a checksum of the entry itself. That last checksum is written last. Until it is complete, the old copy counts.

On start, the newest log area with a valid header is used. For each logical block the newest valid entry wins. An entry that was started but not completed is skipped, and its place is not used again. A gap in the sequence numbers is reported as `FTL_LOG_DAMAGED`. Reads check the data against its checksum and return `FTL_DATA_DAMAGED` on a difference.

## Log renewal

When the log area is full, the other one is erased and gets the current mapping and wear of every block. Its header, with a higher generation number, is written last. A power cut before that leaves the old area in use.

## Wear

Each write uses the least-worn free block. When the difference in erases exceeds `FTL_WEAR_GAP`, the block holding resting data is moved to the most-worn free block, so that the fresh one comes into use. `ftl_level_wear` does the same on request.

## Limits

- Geometry is fixed at compile time: four logical blocks, eight physical blocks, eight pages per block, and 32 bytes per page.
- The flash is an array in RAM. NOR or NAND commands, error correction, bad-block tables, page order, partial-page limits, read disturb and retention are not modeled.
- An erase interrupted by a power cut is not added to the wear count.
- If the newest log entry is damaged later, it cannot be told from an unfinished one, and the older copy is used.
- Every page write rewrites a whole block.
- A half-finished operation is modeled as half the bytes done. Real cells can also be left weak, reading differently from one time to the next.
- No throughput, lifetime or product-safety claim is made.
