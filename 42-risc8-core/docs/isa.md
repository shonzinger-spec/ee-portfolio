# ISA and pipeline details

The core is Harvard-style with 256 16-bit instruction words, 256 8-bit data bytes, and eight 8-bit registers. Instruction memory can be loaded through the `imem_we`, `imem_waddr`, and `imem_wdata` programming port. Register zero is hardwired by suppressing writes to index zero. All instructions are 16 bits.

| Opcode | Operation | Encoding |
|---|---|---|
| `0` | NOP | all zero |
| `1` | ADD | `op, rd[11:9], rs1[8:6], rs2[5:3], 000` |
| `2` | SUB | same R format |
| `3` | AND | same R format |
| `4` | OR | same R format |
| `5` | XOR | same R format |
| `6` | ADDI | `op, rd, rs1, signed imm6` |
| `7` | LD | `op, rd, base rs1, signed byte offset6` |
| `8` | ST | `op, source rd, base rs1, signed byte offset6` |
| `9` | BEQ | `op, rs1 in rd field, rs2 in rs1 field, signed PC offset6` |
| `A` to `E` | no operation | unused |
| `F` | HALT | opcode `F`; no later instruction runs |

The pipeline resolves conditional branches in EX and flushes younger IF/ID work. A load immediately followed by a consumer stalls fetch/decode for one cycle; EX/MEM and MEM/WB forwarding cover other dependencies. A program takes one clock per instruction, one more for each such stall, two more for each taken branch, and four to finish. Data memory is byte-addressed and has no protection or alignment checks. There are no interrupts, exceptions, privilege modes, caches, multi-cycle units, or formal timing constraints. The design synthesizes in Yosys without problems, but both memories become 6,144 flip-flops because they are read without a clock. Timing has not been analyzed. This RTL is a teaching core and needs further work before any use beyond simulation.
