# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also extended the tests. Nothing in the design itself had to change.

## Findings

**No errors were found in the encryption core.** Byte order, S-box, row shifts, column mixing, key schedule, round rules and the pipeline are correct. The tests were weak, and have been extended:

- They used five blocks. Now 2,000 random keys and blocks are compared with a separate AES-128, written from the standard, that calculates its S-box instead of using a table. During the review, 400 random blocks also matched OpenSSL.
- Gaps in the input were described in the README but never tested. They now are, together with the exact delay of 11 clock edges and a reset in mid-stream.
- The gate changed only one S-box entry. It now breaks eighteen rules, and a test catches each.

## Remaining limits

**Do not use this core to protect real data.** It has no protection against attacks that measure power or timing, or that inject faults. Keys and partly encrypted data stay in its registers until they are overwritten. It encrypts single blocks only: no decryption, operating mode or authentication. It synthesizes in Yosys, but timing was not analyzed and no hardware was tested.
