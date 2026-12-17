# Data-center power telemetry RTL

## In plain words

**How can hardware summarize 32 three-phase power feeds without storing every sample?**

1. Each valid clock cycle supplies voltage and current readings for all three phases of every monitored branch.
2. Parallel circuits square the readings and accumulate them over a fixed window, then calculate the square root of each mean.
3. A published value represents the effective magnitude for one complete window. Check the sample count at the update to see whether gaps in valid data affected timing.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#190)** · [View the testbench script](scripts/waveform.sh)

[![Power telemetry logic · Signal · Time (ns)](../docs/motion/190.gif)](https://shonzinger-spec.github.io/ee-portfolio/#190)

**Reading the results**

Follow `sample_count` until a window closes. Compare `windows_completed` and `data_valid` with the later register read. This distinguishes the moment a result becomes available from the moment a reader retrieves it.

## Implementation

This project implements windowed RMS telemetry for 32 three-phase branch monitors. Each valid sample cycle supplies simultaneous signed 16-bit ADC codes for Va/Vb/Vc and Ia/Ib/Ic across all monitors. The RTL squares and accumulates every channel in parallel, then publishes integer RMS magnitudes at each non-overlapping power-of-two sample window. A 32-bit AXI-Lite slave exposes those metrics and a completed-window counter.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Build and simulate

The RTL is Verilog-2005 style; the testbench runs with Icarus Verilog 11 or newer.

```sh
make test
make negative-gate
```

The default design uses `MONITORS=32` and `WINDOW_LOG2=12` (4096 valid samples per reported window). Integrators can override the parameters. Samples are accepted on every rising edge with `sample_valid=1`; there is no input backpressure. The window counter advances only for valid samples. Metrics hold their last published value between window boundaries.

## Channel order and register map

For monitor `m`, the flat metric index is `m*6 + signal`, where signal order is Va, Vb, Vc, Ia, Ib, Ic. RMS register address is `0x100 + 4*index`. The default last channel (monitor 31 Ic) is at `0x3FC`.

| Address | Read | Write |
| --- | --- | --- |
| `0x000` | bit 0: at least one RMS window has completed since reset or status clear | bit 0 with byte strobe 0 clears the data-valid status |
| `0x004` | completed window count | DECERR |
| `0x008`–`0x0FC` | reserved, DECERR | reserved, DECERR |
| `0x100`–`0x3FC` | unsigned 16-bit RMS ADC code in bits 15:0; upper bits zero | DECERR |

AW and W handshakes are buffered independently; B and R responses remain valid until accepted. Unsupported, unaligned, or out-of-range accesses return DECERR (`2'b10`). The RMS calculation uses floor of the integer square root of the window mean-square. Negative input codes are squared as signed values; the magnitude of -32768 is represented as unsigned 32768.

## Implementation limits

This is a digital telemetry core only. ADC scaling, calibration, voltage/current phase alignment, frequency tracking, power factor, real/reactive power, watt-hour integration, sample-clock CDC, AXI interconnect integration, and fault protection are outside scope. The parallel square and integer-square-root datapath is intentionally resource intensive; no FPGA synthesis, timing closure, throughput-on-board, or power estimate is claimed. The fixed window is a sample-count window and does not guarantee an exact mains-cycle window unless the sampling rate and selected window are configured accordingly. The design is not a revenue meter, protection relay, or certified safety function.

## Opus review required

See [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md). Independent review is still pending.
