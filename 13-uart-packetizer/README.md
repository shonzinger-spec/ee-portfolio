# 13 - UART packetizer and CRC-32 data-link simulator

## In plain words

**How does a serial receiver find the next message after a byte gets damaged?**

1. The sender wraps a payload in a frame with a length and a checksum calculated from the data.
2. The receiver builds a frame one byte at a time, checks its bounds and recomputes the checksum before releasing the payload.
3. Feed it a damaged frame followed by a valid one. The useful test is whether it rejects the bad payload and still delivers the next message intact.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#13)**

[![UART frame recovery · Wire length · Payload (bytes)](../docs/motion/13.gif)](https://shonzinger-spec.github.io/ee-portfolio/#13)

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Uart fault sweeps](docs/img/uart_fault_sweeps.png)

## Design and test details

- **What it is:** a small C99 data-link library that turns telemetry payloads into framed UART bytes and parses them back. Each frame has explicit start and end markers, escapes bytes that could look like those markers, carries a sequence number and payload length, and ends with a CRC-32 checksum.
- **Why it matters:** a UART receiver sees a stream, not messages. Without unambiguous framing, one truncated or corrupted byte can make the receiver swallow the next message or interpret garbage as valid data. Delimiters, byte escaping, a length check, a checksum, and a bounded recovery rule work together so a bad frame is rejected and the receiver can look for the next frame.
- **What was done:** I built the protocol core and incremental receiver state machine in warning-clean C99, including a table-driven CRC-32/ISO-HDLC engine, bounded buffers, separate CRC/length/framing/escape/oversize counters, and resynchronisation after malformed input. A Python harness compiles the C code and runs deterministic corruption, tail-truncation, bit-clear, and random-byte cases. The evidence is a 16-check validation script, 42 pytest checks, 10 deliberately broken protocol variants, and an AddressSanitizer/UndefinedBehaviorSanitizer fuzz run.
- **Headline result:** all **16/16** validation checks pass, all **42** pytest checks pass, and all **10/10** negative-gate mutants are caught. The CRC check vector is `0xCBF43926`; a deterministic sweep clears one data bit in **30** of **300** frames, rejects exactly those **30**, and recovers the other **270**. A separate tail-truncation sweep sends **120** frames, discards **60** truncated frames, and recovers the **60** complete following frames.
- **Try it:** `python3 main.py`

Everything is simulation. The implementation starts after the UART has already produced bytes; it does not model electrical signalling, baud rate, start/stop-bit errors, DMA, interrupts, or flow control. No UART hardware, capture file, field deployment, or production/protocol-compliance claim is included.

| Item | Value |
|---|---|
| Frame markers | `SOF=0x7E`, `EOF=0x7F` |
| Byte stuffing | `ESC=0x7D`, escaped byte = original XOR `0x20` |
| Body layout | sequence = 2 bytes little-endian, length = 2 bytes little-endian, payload, CRC-32 = 4 bytes little-endian |
| CRC | CRC-32/ISO-HDLC, normal polynomial `0x04C11DB7`, reversed/reflected table form `0xEDB88320`, initial/final XOR `0xFFFFFFFF`, check value `0xCBF43926` |
| Bounds | maximum payload = 512 bytes; fixed decoded-body capacity = 520 bytes |
| Receiver rules | exact length, checksum, canonical reserved-byte escape, malformed-escape, oversize, and unexpected-SOF handling; only length- and CRC-valid packets are emitted |
| Recovery | discard the damaged frame and restart at the next unescaped `SOF`; parser state remains bounded |

## Quick start

Python 3, pytest, and a C99 compiler are the only requirements. The C sources use the standard library only.

```
python3 -m pip install -r requirements.txt
python3 main.py                    # 16 deterministic validation checks
python3 -m pytest -v               # 42 unit and regression checks
python3 tools/negative_gate.py     # 10 isolated protocol mutants
python3 tools/sanitizer_check.py   # ASan/UBSan random-byte run
```

The C library exposes the encoder, incremental parser, CRC update/finalize functions, packet type, and parser counters in `uart_packet/protocol.h`.

## Engineering why

The first trade-off is transparency versus wire overhead. Raw `SOF`, `EOF`, and `ESC` bytes are escaped, so a payload can contain any byte value without confusing the receiver. Each reserved payload byte costs two wire bytes, but it removes the ambiguity that makes naive delimiter protocols fail. The receiver accepts only the canonical continuation bytes for those three reserved values.

The second trade-off is recovery versus memory growth. The receiver uses one fixed decoded-body buffer. A frame that grows beyond the buffer is counted, discarded, and ignored until the next unescaped `SOF`; malformed input cannot make the parser allocate more memory. The parser also checks the declared payload length against the exact number of decoded body bytes before it trusts the checksum result.

The third trade-off is checksum coverage versus resynchronisation. CRC-32 covers the sequence, length, and payload, so a changed data bit is rejected instead of being delivered as a valid packet. The CRC cannot repair a lost frame, and it is not a security mechanism. Recovery comes from the framing state machine: an unexpected `SOF` starts a new candidate frame, while a tail-truncated frame is discarded at the next frame marker.

The bit-fault simulation is deliberately narrow: it clears one selected payload data bit in the already-framed byte stream. That tests payload corruption and frame recovery without pretending to model an analog UART. The truncation sweep removes a frame suffix, so it covers prefix clipping rather than arbitrary middle-byte deletion. Start-bit loss, stop-bit errors, electrical noise, and line-noise spectra remain outside this project.

The escaped-byte fault test clears a data bit in the transformed payload byte and verifies that the preceding `ESC` marker remains unchanged. If that corruption creates a non-canonical continuation, the receiver rejects it as an escape fault; otherwise the CRC rejects the altered payload.

## Verification

Each block below is copied from the log named above it. Every number quoted in this README comes from those generated logs. Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (`docs/main_py.log`). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, Apple clang version 21.0.0 (clang-2100.0.123.102)
UART Packetizer & CRC-32 - deterministic C99 validation
configuration: synthetic framed byte streams; no hardware or capture
protocol: SOF=0x7E EOF=0x7F ESC=0x7D ESC_XOR=0x20
fields: sequence=2 bytes LE, length=2 bytes LE, CRC-32=4 bytes LE
CRC-32/ISO-HDLC: normal_polynomial=0x04C11DB7 reversed_polynomial=0xEDB88320 init/final_xor=0xFFFFFFFF max_payload=512 bytes
[1] Protocol primitives and boundaries
[2] Corruption, bounds, and malformed-input rejection
[3] Resynchronisation and deterministic fault sweeps
  C01 CRC-32/ISO-HDLC known vector                               0xCBF43926                         PASS
  F01 normal packet round trip                                   sequence=0x1234, bytes=35          PASS
  F02 all byte values survive escaping                           payload_bytes=256                  PASS
  F03 empty and maximum payload boundaries                       empty=1, maximum=512               PASS
  F04 incremental parsing across chunk boundaries                frames=60, chunk_sizes=1,7         PASS
  X01 payload bit corruption is rejected by CRC                  packets=0, crc_errors=1            PASS
  X02 declared-length mismatch is rejected                       packets=0, length_errors=1         PASS
  X03 encoder rejects oversized payload                          input_bytes=513, exit_code=2       PASS
  X04 receiver bounds an oversized raw frame                     oversize_errors=1, max_buffer_used=520 PASS
  X05 trailing escape is rejected                                escape_errors=1                    PASS
  X06 non-canonical escape continuations are rejected            packets=0, escape_errors=2         PASS
  R01 receiver resynchronizes after a truncated frame            recovered=1, framing_errors=1      PASS
  R02 receiver resynchronizes after a prefix-truncated frame     recovered=1, framing_errors=1      PASS
  B01 single data-bit clears reject affected frames              recovered=270, crc_errors=30       PASS
  B02 tail-truncation sweep recovers following clean frames      recovered=60, framing_errors=60    PASS
  Z01 deterministic random-byte input stays bounded              bytes=65536, packets=0, max_buffer_used=369 PASS
METRIC c01_passed 1
METRIC crc_known_vector 0xCBF43926
METRIC f01_passed 1
METRIC f02_passed 1
METRIC reserved_payload_bytes 256
METRIC max_reserved_byte_wire_expansion 2
METRIC f03_passed 1
METRIC maximum_payload_bytes 512
METRIC f04_passed 1
METRIC chunk_boundary_frames 60
METRIC x01_passed 1
METRIC x02_passed 1
METRIC x03_passed 1
METRIC x04_passed 1
METRIC parser_buffer_capacity_bytes 520
METRIC x05_passed 1
METRIC x06_passed 1
METRIC r01_passed 1
METRIC r02_passed 1
METRIC b01_passed 1
METRIC bit_drop_frames_sent 300
METRIC bit_drop_frames_recovered 270
METRIC bit_drop_frames_rejected 30
METRIC b02_passed 1
METRIC clipping_frames_sent 120
METRIC clipping_frames_recovered 60
METRIC clipping_frames_discarded 60
METRIC z01_passed 1
METRIC fuzz_input_bytes 65536
METRIC fuzz_packets_emitted 0
16/16 checks passed
exit code 0
```

### Unit and regression tests

`python3 -m pytest -v` (`docs/pytest.log`): the suite covers the CRC known vector and an independent `zlib` cross-check, every byte value, empty and maximum payloads, arbitrary chunk boundaries, length and CRC faults, canonical and malformed escapes, truncated frames, deterministic bit clears, random bytes, bounded-buffer behaviour, and CLI behaviour.

```
$ python3 -m pytest -v   # 2026-12-14, Python 3.13.2, Apple clang version 21.0.0 (clang-2100.0.123.102)
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0 -- /Library/Frameworks/Python.framework/Versions/3.13/bin/python3
cachedir: .pytest_cache
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/13-uart-packetizer
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 42 items

tests/test_protocol.py::test_crc_matches_known_iso_hdlc_vector PASSED    [  2%]
tests/test_protocol.py::test_crc_of_empty_input_is_zero PASSED           [  4%]
tests/test_protocol.py::test_crc_matches_zlib_for_multiple_lengths[1] PASSED [  7%]
tests/test_protocol.py::test_crc_matches_zlib_for_multiple_lengths[7] PASSED [  9%]
tests/test_protocol.py::test_crc_matches_zlib_for_multiple_lengths[31] PASSED [ 11%]
tests/test_protocol.py::test_crc_matches_zlib_for_multiple_lengths[256] PASSED [ 14%]
tests/test_protocol.py::test_crc_matches_zlib_for_multiple_lengths[1024] PASSED [ 16%]
tests/test_protocol.py::test_crc_matches_zlib_for_multiple_lengths[65536] PASSED [ 19%]
tests/test_protocol.py::test_normal_packet_round_trip PASSED             [ 21%]
tests/test_protocol.py::test_every_byte_value_survives_escaping PASSED   [ 23%]
tests/test_protocol.py::test_reserved_delimiters_are_escaped_on_wire PASSED [ 26%]
tests/test_protocol.py::test_empty_payload_is_valid PASSED               [ 28%]
tests/test_protocol.py::test_maximum_payload_round_trips PASSED          [ 30%]
tests/test_protocol.py::test_encoder_rejects_one_byte_over_maximum PASSED [ 33%]
tests/test_protocol.py::test_sequence_uses_little_endian_wire_order PASSED [ 35%]
tests/test_protocol.py::test_parser_accepts_arbitrary_chunk_boundaries[1] PASSED [ 38%]
tests/test_protocol.py::test_parser_accepts_arbitrary_chunk_boundaries[2] PASSED [ 40%]
tests/test_protocol.py::test_parser_accepts_arbitrary_chunk_boundaries[3] PASSED [ 42%]
tests/test_protocol.py::test_parser_accepts_arbitrary_chunk_boundaries[7] PASSED [ 45%]
tests/test_protocol.py::test_parser_accepts_arbitrary_chunk_boundaries[13] PASSED [ 47%]
tests/test_protocol.py::test_parser_accepts_arbitrary_chunk_boundaries[257] PASSED [ 50%]
tests/test_protocol.py::test_parser_accepts_arbitrary_chunk_boundaries[4096] PASSED [ 52%]
tests/test_protocol.py::test_payload_corruption_is_rejected_by_crc PASSED [ 54%]
tests/test_protocol.py::test_sequence_corruption_is_rejected_by_crc PASSED [ 57%]
tests/test_protocol.py::test_declared_length_too_high_is_rejected PASSED [ 59%]
tests/test_protocol.py::test_declared_length_too_low_is_rejected PASSED  [ 61%]
tests/test_protocol.py::test_noncanonical_escape_continuation_is_rejected[]-}}] PASSED [ 64%]
tests/test_protocol.py::test_noncanonical_escape_continuation_is_rejected[a-}A] PASSED [ 66%]
tests/test_protocol.py::test_reserved_payload_bit_clear_keeps_escape_marker PASSED [ 69%]
tests/test_protocol.py::test_clearable_bit_selection_skips_zero_byte PASSED [ 71%]
tests/test_protocol.py::test_trailing_escape_before_eof_is_rejected PASSED [ 73%]
tests/test_protocol.py::test_escape_at_end_of_stream_is_rejected PASSED  [ 76%]
tests/test_protocol.py::test_unexpected_sof_resynchronizes_at_next_frame PASSED [ 78%]
tests/test_protocol.py::test_truncated_frame_does_not_poison_next_frame PASSED [ 80%]
tests/test_protocol.py::test_prefix_truncated_frame_does_not_poison_next_frame PASSED [ 83%]
tests/test_protocol.py::test_single_data_bit_clear_is_rejected_and_clean_frames_survive PASSED [ 85%]
tests/test_protocol.py::test_tail_truncation_sweep_recovers_only_complete_frames PASSED [ 88%]
tests/test_protocol.py::test_random_bytes_do_not_crash_or_emit_invalid_packets PASSED [ 90%]
tests/test_protocol.py::test_oversized_raw_frame_stays_within_buffer_capacity PASSED [ 92%]
tests/test_protocol.py::test_parser_does_not_leak_state_after_bad_frame PASSED [ 95%]
tests/test_protocol.py::test_cli_help_exits_successfully PASSED          [ 97%]
tests/test_protocol.py::test_cli_rejects_invalid_command PASSED          [100%]

============================== 42 passed in 1.93s ==============================
exit code 0
```

### Negative gate

`python3 tools/negative_gate.py` (`docs/negative_gate.log`): each mutant changes one isolated C-source safeguard. A mutant counts as caught only when at least one named validation check fails; a compiler error or harness crash does not count.

```
$ python3 tools/negative_gate.py   # 2026-12-14, Python 3.13.2
UART Packetizer & CRC-32 - negative gate (one broken safeguard each)
baseline: all checks pass
  M1   CRC table entry changed                          caught      failing: C01
  M2   CRC final XOR removed                            caught      failing: C01
  M3   exact decoded-length check removed               caught      failing: X02
  M4   oversize error counter removed                   caught      failing: X04
  M5   non-canonical escape continuation check removed  caught      failing: X06
  M6   unexpected-SOF resynchronisation removed         caught      failing: R01, R02, B02
  M7   received-CRC comparison inverted                 caught      failing: F01, F02, F03, F04, X01, R01, R02, B01, B02
  M8   wire-byte escaping disabled                      caught      failing: F02, F03, F04, B01, B02
  M9   sequence decoded as big endian                   caught      failing: F01, F02, F04, B01, B02
  M10  receiver escape XOR removed                      caught      failing: F02, F03, F04, X06, B01, B02

10/10 mutants caught
exit code 0
```

### AddressSanitizer and UndefinedBehaviorSanitizer

`python3 tools/sanitizer_check.py` (`docs/sanitizers.log`) compiles the C99 sources with both sanitizers and feeds them deterministic random bytes. The run emitted no packet and the parser's recorded maximum buffer use stayed at its fixed bound.

```
$ python3 tools/sanitizer_check.py   # 2026-12-14, Python 3.13.2
UART Packetizer & CRC-32 - ASan/UBSan fuzz check
METRIC fuzz_input_bytes 1000000
STATS crc_errors=0 length_errors=1285 framing_errors=2493 escape_errors=1238 oversize_errors=6 packets_emitted=0 max_buffer_used=520
PASS
exit code 0
```

## Limitations

- This is a byte-stream data-link example. It does not validate a physical UART, line voltage, baud rate, start/stop-bit framing, DMA, interrupt timing, or flow control.
- The bit-drop case clears a selected payload data bit after framing. It does not simulate analog noise, start-bit loss, stop-bit errors, or a UART receiver's bit-clock recovery.
- The truncation case removes a frame suffix. It does not test arbitrary middle-byte deletion.
- CRC-32 detects accidental corruption; it is not authentication, encryption, or a defence against deliberate modification.
- The fixed limits are engineering choices for this example, not recommendations for another system.
- No hardware was built, and the results are not a throughput, reliability, safety, regulatory, or production-readiness claim.

## Project layout

```
uart_packet/protocol.h     public C99 API, frame constants, packet and parser types
uart_packet/protocol.c     table-driven CRC, encoder, bounded receiver state machine
uart_packet/uart_cli.c     binary stdin/stdout helper used by the validation harness
main.py                    deterministic 16-check validation and fault sweeps
tests/test_protocol.py     42 pytest unit and regression checks
tools/negative_gate.py     10 isolated source mutants
tools/sanitizer_check.py   ASan/UBSan compile and random-byte run
docs/                      generated validation, pytest, negative-gate, and sanitizer logs
REVIEW_RECORD.md           independent review findings, fixes, and final verdict
```

## Credits

- **Author:** Shon Zinger designed the portfolio scope, specified the evidence gates, reviewed the implementation choices, and integrated the verified project.
- **AI assistance:** Codex produced an early Python-only draft under the author's direction. Claude rebuilt the project around a C99 protocol core, added the deterministic fault model, tests, mutation gate, sanitizer evidence, and documentation. An independent fresh-context review found escape-grammar, fault-injection, mutant-isolation, and wording defects; those findings were fixed and re-verified before release. The author remains responsible for the design and verification decisions.

*(simulated, open source)*
