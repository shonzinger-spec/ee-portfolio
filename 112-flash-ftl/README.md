# Raw-flash wear-leveling translation layer

## In plain words

**How can flash storage change one logical block without losing its previous contents mid-write?**

1. The simulator keeps a table that maps the block number seen by software to a location in flash.
2. For an update it writes a replacement into a different physical block, then changes which copy the mapping selects.
3. Follow a repeated write to the same logical address. The returned data should change even though the caller continues using the same block number.

**What the tests check**

The tests cut power halfway through every single chip operation of a test run and start again from what the flash holds. The old or the new version of the page must survive, and nothing else may change. Another test writes 20,000 times to one block, with 21 restarts. All eight physical blocks end with between 2,591 and 2,601 erases.

[View the test log](docs/verification.log)

## Implementation

A pure C host simulator for logical-to-physical erase-block mapping on raw NOR/NAND-style flash. It uses copy-on-write block updates, least-erased spare allocation, and a log of mappings, wear and data checksums. The log alternates between two areas, so it never fills up. Blocks that rest are moved by themselves once wear differs by more than eight erases.

```bash
./scripts/run_tests.sh
bash tests/negative_gate.sh   # breaks 24 rules one at a time
```

Call `ftl_format` once, then `ftl_mount` at every start. Damaged data gives an error and is never returned. The project simulates storage in RAM; it does not ship a hardware driver or filesystem. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
