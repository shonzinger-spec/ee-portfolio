# Raw-flash wear-leveling translation layer

## In plain words

**How can flash storage change one logical block without losing its previous contents mid-write?**

1. The simulator keeps a table that maps the block number seen by software to a location in flash.
2. For an update it writes a replacement into a different physical block, then changes which copy the mapping selects.
3. Follow a repeated write to the same logical address. The returned data should change even though the caller continues using the same block number.

**What the tests check**

The tests cut power at different points in an update and rebuild the mapping from the journal. Check which version survives before and after the commit marker. Separate wear tests track how the choice of spare block distributes erase cycles.

[View the test log](docs/verification.log)

## Implementation

A pure C host simulator for logical-to-physical erase-block mapping on raw NOR/NAND-style flash. It uses copy-on-write block updates, least-erased spare allocation, erase-count tracking, an append-only metadata journal with CRC and commit marker, reboot recovery, and static wear-level relocation.

```bash
./scripts/run_tests.sh
cc -std=c11 -Wall -Wextra -pedantic -fsanitize=address,undefined -Iinclude src/ftl.c tests/test_ftl.c -o /tmp/ftl_test && /tmp/ftl_test
```

The test harness injects power cuts after erase, after data copy, and after the journal body but before its commit marker. It verifies that only committed mappings become visible after recovery. The project simulates storage in RAM; it does not ship a hardware driver or filesystem. See [model notes and limits](docs/model.md). **Opus review is required before considering it verified.**
