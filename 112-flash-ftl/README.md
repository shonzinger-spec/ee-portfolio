# Raw-flash wear-leveling translation layer

A pure C host simulator for logical-to-physical erase-block mapping on raw NOR/NAND-style flash. It uses copy-on-write block updates, least-erased spare allocation, erase-count tracking, an append-only metadata journal with CRC and commit marker, reboot recovery, and static wear-level relocation.

```bash
./scripts/run_tests.sh
cc -std=c11 -Wall -Wextra -pedantic -fsanitize=address,undefined -Iinclude src/ftl.c tests/test_ftl.c -o /tmp/ftl_test && /tmp/ftl_test
```

The test harness injects power cuts after erase, after data copy, and after the journal body but before its commit marker. It verifies that only committed mappings become visible after recovery. The project simulates storage in RAM; it does not ship a hardware driver or filesystem. See [model notes and limits](docs/model.md). **Opus review is required before considering it verified.**
