# 77 - MIL-STD-1553B-style avionics bus protocol handler (BC / RT / BM simulator)

## In plain words

**How can a receiver tell a valid avionics message from a malformed one?**

1. The transmitter represents each bit with a timed transition and adds a synchronization pattern and parity bit to each word.
2. The receiver checks the transitions, identifies the word type and checks parity before interpreting the fields.
3. An injected timing error and a parity error exercise different checks. Their reported causes help distinguish a damaged waveform from an inconsistent word.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#77)**

[![Avionics bus timing · Bus · Half-bit](../docs/motion/77.gif)](https://shonzinger-spec.github.io/ee-portfolio/#77)

## Simulation output

![Bus waveform](docs/img/bus_waveform.png)

## Design and test details

- **What it is:** a data-link-layer **simulator** of a deterministic avionics bus in the style of MIL-STD-1553B: a primary **Bus Controller (BC)** runs a cyclic schedule of messages, **Remote Terminals (RTs)** answer with flight-surface sensor payloads and a status word, and a passive **Bus Monitor (BM)** logs every word without ever driving the bus. Words are 20 bit-times at 1 Mbps with **Manchester II bi-phase** encoding (bit 1 = high-to-low), a 3-bit-time sync (distinct for command vs data), and an **odd parity** bit; a dead RT triggers the **response-timeout** path (14 us), one retry, then a fault flag.
- **Why it matters:** determinism is the whole point of this bus class - the BC must know exactly when an RT is allowed to talk, every word must be unambiguous on the wire (sync + Manchester + parity), and a silent RT must be detected by timeout, not by guessing. Getting the Manchester convention backwards, the parity even, the sync swapped, or the timeout disabled breaks exactly those guarantees.
- **What was done:** `bus1553/manchester.py` (bi-phase codec with violation detection), `bus1553/word.py` (sync, command-word fields, odd parity, 40-half-bit word encode/decode with SyncError/ParityError), `bus1553/bus.py` (Bus/BC/RT/BM, schedule execution, timeout-retry-fault). Verified the usual way: a 13-check validation script, 7 pytest tests, and 8 mutants of the protocol that the checks must catch.
- **Headline result:** all **13/13** checks pass - Manchester roundtrip on 256 bits with (1,1)/(0,0) rejected as violations; words are exactly 40 half-bits with distinct cmd/data sync; odd parity verified both ways and single-bit corruption raises ParityError; the 4-message schedule executes in order with decoded fields (RT5 sa1 n3 tr1, RT5 sa2 n2 tr0, RT9 sa1 n1 tr1, RT7 sa3 n1 tr1); BC->RT payload `0x0A11, 0x0B22` delivered verbatim; RT5 sensor payload `0x1A2B, 0x3C4D, 0x5E6F` returned; 3 status words `0x0800`; BM logged all 13 words from BC/RT sources only; dead RT9 produced 2 timeouts (28 half-bits = 14 us) + 1 fault; idle gaps recorded between words. **7/7** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is a simulation of a textbook protocol description. No avionics hardware, no 1553 transceiver, and no MIL-STD-1553 compliance claim.

| Item | Value |
|---|---|
| Bus (simulated) | 1 Mbps, 20 us/word, Manchester II, odd parity, cmd/data sync, 14 us response timeout, BC retry x1 then fault |
| Manchester | bit 1 = (1,0), bit 0 = (0,1); invalid pairs raise ManchesterError; 256-bit roundtrip exact |
| Word | 40 half-bits = 6 sync + 17 Manchester bits (16 info + parity); cmd fields: addr[5] tr[1] subaddr[5] count[5] |
| Schedule | RT5 sa1 n3 RT->BC (sensors 0x1A2B/0x3C4D/0x5E6F), RT5 sa2 n2 BC->RT (0x0A11/0x0B22), RT9 (dead) timeout+fault, RT7 sa3 n1 |
| Fault handling | dead RT9: 2 timeouts @14 us, 1 fault, bc.faults = [9] |
| BM | logged 13 words, sources BC/RT5/RT7 only - never transmits |
| Determinism | fixed schedule, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 13 checks, metrics, figure in docs/img/  (~1 s)
python3 -m pytest                # 7 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken protocol versions  (~3 s)
```

The library on its own:

```python
from bus1553 import Bus, RT
bus = Bus()
bus.add_rt(RT(addr=5, alive=True, status=0x0800, data={1: [0x1A2B]}))
events = bus.bc.run_schedule([(5, 1, 1, 1)])     # RT->BC read
print([hex(e["word"]) for e in events if e["ev"] == "data"])
```

## Engineering why

Each layer is pinned by an independent check: the codec by roundtrip + convention + violation (M01-M03), the word by wire length, sync identity, parity both directions and error types (W01-W03), and the bus by message order, decoded command fields, payload integrity in both directions, status words, BM passivity, and the timeout/retry/fault sequence (B01-B07). The mutants attack one safeguard each - even parity, swapped sync, flipped Manchester, address-ignoring RT, stripped timeouts, off-by-one word count, transmitting BM, unvalidated sync - and each is caught by failing checks.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was involved.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  M01 encode->decode roundtrip on a 256-bit pattern        256 bits, match=True                           PASS
  M02 bit 1 = high-to-low (1,0); bit 0 = (0,1) ...         enc(1)=[1, 0]                                  PASS
  M03 invalid half-bit pair raises ManchesterError         raised                                         PASS
  W01 word = 40 half-bits ...                              len 40/40, sync cmd=(1, 1, 1, 0, 0, 0)         PASS
  W02 odd parity ...                                       parity(16 ones)=1                              PASS
  W03 corrupted word -> ParityError; garbage sync -> SyncError  parity detected=True                     PASS
  B01 4 messages in order; decoded cmd fields correct      RT5 sa1 n3 tr1; RT5 sa2 n2 tr0; ...            PASS
  B02 BC->RT payload delivered verbatim                    BC data = ['0xa11', '0xb22']                   PASS
  B03 RT->BC sensor payload returned (3 words)             RT5 data = ['0x1a2b', '0x3c4d', '0x5e6f']      PASS
  B04 every answered message ends with an RT status word   3 status words, words=['0x800', ...]          PASS
  B05 BM logged every word, never transmitted              BM log 13 words, srcs=['BC', 'RT5', 'RT7']     PASS
  B06 dead RT9: timeout 14 us, retry, fault                timeouts=2 fault=9 faults=[9]                  PASS
  B07 idle gaps between words/messages                     idle half-bits total = 26                      PASS

13/13 checks passed
exit code 0
```

Figure: `docs/img/bus_waveform.png` (Manchester II waveform of one RT->BC message: cmd + 3 data + status words).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_bus1553.py .......                                                  [100%]

============================== 7 passed in 0.01s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   even parity instead of odd           caught      failing: W02
  M2   cmd/data sync swapped                caught      failing: W01, W03
  M3   Manchester convention flipped        caught      failing: M02
  M4   RT answers any address               caught      failing: B04, B05, B06
  M5   timeout/fault events stripped        caught      failing: B06
  M6   word count off by one                caught      failing: B01
  M7   BM transmits onto the bus            caught      failing: B05
  M8   sync not validated on decode         caught      failing: W01, W03

8/8 mutants caught
exit code 0
```

## Layout

```
bus1553/                   manchester.py (codec), word.py (sync/parity/fields), bus.py (Bus/BC/RT/BM)
main.py                    13-check validation script + figure
tests/                     7 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
