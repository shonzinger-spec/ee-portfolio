# 8b/10b Serial Link Core

## In plain words

**How does a receiver find byte boundaries in a continuous stream of bits?**

1. The encoder maps each byte into a ten-bit pattern while tracking the balance of ones and zeros.
2. The receiver looks for a distinctive alignment symbol, groups the stream into words and checks whether each pattern is valid for the running balance.
3. Compare a shifted stream with a corrupted symbol. Losing the word boundary and receiving a bad code can produce different error indications.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#220)** · [View the testbench script](scripts/waveform.sh)

[![8b/10b serial link · Signal · Time (ns)](../docs/motion/220.gif)](https://shonzinger-spec.github.io/ee-portfolio/#220)

**Reading the results**

Compare `sr_comma` and `sr_locked` as the receiver finds alignment. Then inspect `sr_byte_valid` and `sr_code_err`. The distinction matters because recovering a word boundary and accepting the contents of a word are separate decisions.

## Implementation

Verilog-2001 example of a byte encoder, decoder, simple packet wrapper, and digital serial word aligner. The implementation uses the IBM 8b/10b code tables, tracks running disparity, recognizes K28.5 as the comma, and counts code, disparity, and unexpected-comma-phase errors.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Run

Requirements: Python 3, GNU Make, Icarus Verilog, and `vvp`.

```sh
make test
make demo
```

`make test` regenerates the checked-in lookup cases, checks 29 published code vectors, exhaustively round-trips all 256 data bytes from both running-disparity states, checks all 12 legal K characters, distinguishes invalid codes from disparity errors, and tests comma alignment at all 10 bit phases. The packetizer test checks the sample K28.5/payload/K29.7 sequence. Results are in `docs/make_test.log`: 29 reference vectors pass, the link-core bench passes 1081 checks, and the packetizer bench passes 3 checks. The case counts above are the loops in `tests/tb_link_core.v`.

## Modules

- `encoder_8b10b`: one symbol per cycle, `in_ready` is always high. `in_ctrl=0` encodes D.x.y; `in_ctrl=1` accepts only the twelve standard K symbols. `out_valid` and `out_code_err` are one-cycle pulses. Running disparity starts negative (`rd_state=0`). A rejected K request leaves disparity unchanged.
- `decoder_8b10b`: one symbol per cycle. A code is accepted only when valid for current running disparity. `out_code_err` means the 10-bit pattern is not a legal code; `out_disp_err` means it is legal only at the opposite running disparity. Errors preserve decoder disparity. Valid symbols update it.
- `tx_packetizer_8b10b`: sample framing convention that emits K28.5, payload bytes, then K29.7. It is illustrative link framing and does not implement any protocol's packet format, CRC, scrambling, or physical serializer.
- `rx_word_aligner`: samples one serial bit on each `bit_valid` clock, scans a sliding 10-bit window for either K28.5 polarity, then emits the comma and following 10-bit symbols MSB-first. It searches all bit phases and can re-center on a later comma. `comma_offset` reports the comma start phase modulo 10, measured from reset.
- `serial_rx_8b10b`: composes the aligner and decoder and provides saturating 16-bit code/disparity counters. The aligner also saturates a framing counter when a later comma appears away from its expected 10-bit boundary.

### Bit and disparity conventions

10-bit vectors are written in transmitted order `abcdei fghj`; transmit bit order is `code[9]` first. The receive serial input uses that same order. The byte maps as `D.x.y`, with `x=data[4:0]` and `y=data[7:5]`. Running-disparity state `0` is negative and state `1` is positive. Reset initializes both encoder and decoder to negative disparity.

## Limits

This is a synchronous digital functional example. `serial_bit` must already be sampled in the recovered bit-clock domain; `bit_valid` marks each accepted sample. The design does **not** recover an analog sampling clock, implement a PLL/CDR, handle asynchronous clock crossings or metastability, or prove setup/hold margin. There is no serializer primitive, line driver, equalizer, link training, CRC/FCS, or Ethernet/PCIe/Fibre Channel framing.

The comma search recognizes K28.5 in both polarities and deliberately does not treat K28.7 as a comma because K28.7 sequences can create ambiguous overlapping comma patterns. K28.7 remains an encodable and decodable K character. Repeated decoder errors are counted but do not clear `locked`; a later K28.5 re-centers the bit boundary. No synthesis, timing, FPGA board, serial transceiver, or measured link test was run.

## References

- Intel, [8b10b Encoder/Decoder MegaCore Function data sheet](https://cdrdv2-public.intel.com/654541/dsed8b10b.pdf), including K character names and K28.5 alignment use.
- LibSV, [8b/10b coding tables and implementation notes](https://libsv.readthedocs.io/en/latest/encoder_8b10b.html), including 5b/6b, 3b/4b, alternate D.x.7, K-character, and disparity tables.

`tools/gen_tables.py` transcribes the cited coding tables into generated Verilog lookup-case includes. The RTL table cases are checked in so simulators do not need to run Python at elaboration time.
