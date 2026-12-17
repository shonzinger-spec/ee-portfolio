# 93 - Modbus TCP frame parser and SCADA traffic monitor (synthetic capture)

## In plain words

**How can a monitoring system tell which device requests received valid replies?**

1. The parser reads each Modbus message header to determine its length, destination and transaction number.
2. It checks the requested operation and its data fields against the rules for that operation. It then pairs replies with requests using their identifiers.
3. A malformed reply and a missing reply leave different evidence. The summary separates format errors from transactions that never received a matching answer.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#93)**

[![Modbus traffic analysis · Cumulative faults · Frame index](../docs/motion/93.gif)](https://shonzinger-spec.github.io/ee-portfolio/#93)

## Simulation output

![Error categories](docs/img/error_categories.png)

![Fc distribution](docs/img/fc_distribution.png)

![Traffic timeline](docs/img/traffic_timeline.png)

## Design and test details

- **What it is:** a program that ingests raw Modbus/TCP traffic as hex character streams, validates every frame field-by-field (transaction id, protocol id, length field, unit id, function code and its per-function data rules), flags malformed frames with machine-readable error codes, and reports stream statistics - per-function-code counts, fault categories, and which responses actually answered which requests (transaction-ID pairing).
- **Why it matters:** Modbus/TCP is the most widely used industrial control protocol on plant networks, and it has no authentication or framing redundancy beyond its own length field - a SCADA monitor's entire value is telling a legitimate write-single-coil from a corrupted length field that silently swallows the next three frames. The classic parser bugs are all here: accepting a non-zero protocol id, trusting a length field that disagrees with the actual bytes, letting illegal quantities (0, or 126 registers where the spec stops at 125) through, missing the FC5 coil-state rule (only 0x0000/0xFF00 exist), mishandling exception frames, and - the subtle one - failing to resolve FC5/FC6 responses, which are byte-identical echoes of their requests, from the requests themselves.
- **What was done:** I built the whole chain in Python - MBAP + PDU parsing with per-function-code validation rules for FC1-6 and FC15/16 (count bounds, byte-count consistency, coil-state values, exception-code table), a byte-stream parser with a resynchronisation rule that only re-locks onto structurally Modbus candidates (protocol 0, consistent length, supported function code) so a mimicking garbage fragment cannot swallow real frames, a deterministic PLC traffic generator (247-frame capture: reads, writes, register writes, legitimate exceptions, 18 seeded content faults, garbage injections, a truncated snapshot tail) whose per-frame truth labels the parser must reproduce exactly, and a monitor with TID pairing where write-echo responses are resolved contextually from the open transaction table. It is tested the way a validation engineer would: a 12-check scripted validation, 27 unit and regression tests, and 8 deliberately broken versions of the method that the checks must catch.
- **Headline result:** all **247/247** generated frames are found and every verdict matches the truth model, the monitor's statistics match exactly (120/120 transaction pairs, 7/7 exception frames, 11/11 garbage bytes skipped, 17 BAD_FC_DATA + 1 BAD_EXCEPTION faults all flagged with the right code), per-function-code bounds are enforced at the exact spec edges (FC3 accepts 125 and rejects 126, FC1 accepts 2000 and rejects 2001), and a desynchronising length fault mid-stream is survived: the resync recovers the trailing frames behind it.
- **Try it:** `python3 main.py`

Everything is simulation. The PLC traffic, unit ids and register values are synthetic; no PLC, network or SCADA server exists here, and nothing is a claim about any real product or deployment.

| Item | Value |
|---|---|
| Capture | 120 transactions x 2 frames (+ exceptions) = 247 frames; FC3/5/6/16 at 60 frames each; 7 legitimate exceptions (illegal data address); corruption 12 % of frames, content faults only |
| Content faults | 17 BAD_FC_DATA (quantity 0, illegal FC5 coil state 0x1234, FC16 byte-count mismatch) + 1 BAD_EXCEPTION (code 0x7F); all flagged with the exact code the truth model assigns |
| Validation rules | protocol id must be 0; length field must equal 1 + PDU bytes exactly; FC1/2 coils 1-2000, FC3/4 registers 1-125, FC16 registers 1-123, FC15 byte count = ceil(qty/8); FC5 states 0x0000/0xFF00; exception code in the standard table |
| Stream parsing | back-to-back MBAP self-delimiting; resync skips one byte at a time and only RE-LOCKS onto structural Modbus candidates (protocol 0, consistent length, supported FC) - a foreign-protocol fragment mimicking a plausible length (0x1234...0x0004) is rejected and both following frames recovered |
| Monitoring | TID transaction pairing with contextual FC5/FC6 echo resolution (write responses are byte-identical to requests): 120/120 pairs matched, 0 unmatched |
| Edge cases | truncated frame -> TRUNCATED (parse) + tail byte count (stream); hex stream with whitespace/newlines parses byte-identically; empty stream -> 0 frames; deterministic (seed 9300 only) |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware or capture files are needed.

```
pip install -r requirements.txt
python3 main.py                  # 12 checks, metrics, figures in docs/img/  (~2 s)
python3 -m pytest                # 27 unit and regression tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the method  (~15 s)
```

The library on its own:

```python
from modbus_tcp import generate_traffic, TrafficConfig, monitor_stream, hex_to_bytes

tr = generate_traffic(TrafficConfig())
rep = monitor_stream(tr.stream)
print(rep.error_summary(), "| pairs", rep.pairs_matched)
frames, skipped = parse_stream(hex_to_bytes("00 01 00 00 00 06 01 03 00 00 00 02"))
print(frames[0].function_code, frames[0].quantity)
```

## Engineering why

Two design decisions carry the project. The first is that stream faults are separated from structural faults: an injected content fault (quantity 0, illegal coil state, wrong byte count) keeps the MBAP perfectly formed, so the parser finds the frame at its true position and flags the data rule it breaks; a corrupted LENGTH field, by contrast, desynchronises the byte stream - the parser consumes the next frame's header - so it is validated in an isolated single-frame check (V02) plus the truncated-tail edge, and the mid-stream resync check (V04) proves the parser recovers the frames behind such a fault rather than pretending the stream survives intact. The second is the resync acceptance rule: after any skip, the parser only re-locks onto candidates that are structurally Modbus (protocol 0, self-consistent length, supported function code) - without it, a six-byte garbage fragment mimicking a small length field (0x0004) passes its own framing check, swallows the real frame behind it, and loses every frame that follows; E03 uses exactly that mimicking fragment and the negative gate (M7) reverts to the naive walk to prove the rule is load-bearing.

The pairing subtlety is Modbus itself: FC5 and FC6 responses are byte-identical to their requests, so "is this the request or the echo?" is unanswerable from one frame - the monitor resolves it contextually from the open transaction table (a write frame whose TID is open is the echo), and M8 removes that resolution to show the pair count collapse.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
[1] Stream parsing against generator truth
  V01 every generated frame found and verdict-matched      247/247 frame verdicts match (parser found 247) PASS
  S01 monitor statistics match the truth model             errors BAD_FC_DATA 17, BAD_EXCEPTION 1; pairs 120/120; exc 7/7; skipped 11/11 PASS
[2] Isolated structural faults (single-frame streams)
  V02 corrupted length field flagged BAD_LENGTH            length 4 vs 12 B frame: errors [BAD_LENGTH,BAD_FC_DATA] PASS
  V03 protocol id != 0 flagged BAD_PROTOCOL_ID             protocol id 4660, errors [BAD_PROTOCOL_ID]     PASS
  V04 stream resync after a desyncing length fault         recovered 3 frames, resync skipped 2 B around the corrupt frame PASS
[3] Per-function-code bounds
  V05 register/coil count bounds enforced per FC           FC3 125 ok / 126 flagged / 0 flagged; FC1 2000 ok / 2001 flagged PASS
  V06 FC5 coil states restricted to 0x0000/0xFF00          0xFF00 ok; 0x1234 -> [BAD_FC_DATA]             PASS
[4] Exception frames
  V07 exception frames parsed with named codes             FC3 exc code 2 'illegal data address' ok; code 0x7F -> BAD_EXCEPTION PASS
[5] Stream edge cases
  E01 truncated frame flagged, tail bytes counted          parse_frame -> TRUNCATED; stream: 0 frames, 6 B counted (of 6) PASS
  E02 hex stream with whitespace/newlines identical        29 frames from the formatted hex, byte-identical PASS
  E03 resync rejects a mimicking fragment, relocks on MBAP 6 fragment bytes -> skipped 6, frames 2        PASS
  E04 empty stream parses to nothing                       0 frames, 0 skipped                            PASS

12/12 checks passed
```

### Unit and regression tests

`python3 -m pytest` (docs/pytest.log): 27 tests across MBAP parsing, per-function-code rules and bounds, exception framing, hex ingestion, generator truth consistency, length preservation of injected faults, monitor statistics and pairing, and stream edges.

```
tests/test_frames.py ..................                                  [ 66%]
tests/test_traffic_monitor.py .........                                  [100%]

============================== 27 passed in 0.07s ==============================
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log): each mutant breaks exactly one safeguard and must be caught by at least one FAILING check (a crash is reported separately and does not count).

```
baseline: all checks pass
  M1   protocol-id check removed                            caught      failing: V03
  M2   length-consistency check removed                     caught      failing: V02
  M3   quantity bounds removed                              caught      failing: V05
  M4   FC5 coil-state rule removed                          caught      failing: V01, S01, V06
  M5   exception-code table emptied                         caught      failing: V01, S01, V07
  M6   TID transaction pairing disabled                     caught      failing: S01
  M7   resync acceptance rule weakened                      caught      failing: E03
  M8   contextual FC5/FC6 direction removed                 caught      failing: S01

8/8 mutants caught
```

### Figures

| Figure | Shows |
|---|---|
| `docs/img/traffic_timeline.png` | every frame of the capture, coloured by verdict (valid / exception / fault) |
| `docs/img/error_categories.png` | injected fault categories, all flagged by the parser |
| `docs/img/fc_distribution.png` | function-code distribution over the capture |

## Project layout

```
modbus_tcp/frames.py      MBAP + PDU parsing, per-FC rules, exceptions, resync stream parser
modbus_tcp/simulator.py   deterministic PLC traffic + seeded length-preserving fault injector
modbus_tcp/monitor.py     statistics, error categories, TID pairing with echo resolution
main.py                   12-check validation, metrics, figures
tools/negative_gate.py    8 mutants vs the checks
tests/                    27 pytest unit/regression tests
docs/                     logs (pytest, main_py, negative_gate) + figures
```

*(simulated, open source)*
