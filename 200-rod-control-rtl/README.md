# Quad-redundant command monitor — RTL example

## In plain words

**How can a controller notice a failed output when the device echoes the right command?**

1. The digital circuit sends the same command to four channels and collects both the returned command and a current sample from each.
2. It checks the echoed data and electrical response separately, then records faults on the affected channels.
3. Compare the enable bits with the combined interrupt. The interrupt says a fault exists, while the bits show which channels the logic isolated.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#200)** · [View the testbench script](scripts/waveform.sh)

Each rod lights up when its corresponding enable bit is set. The testbench records logic only.

[![Redundant command monitor · Signal · Time (ns)](../docs/motion/200.gif)](https://shonzinger-spec.github.io/ee-portfolio/#200)

**Reading the results**

Compare the command and echo signals first, then inspect the mismatch and short-circuit flags with `channel_enable`. The trace distinguishes a bad response on one channel from the shared indication that something needs attention.

## Implementation

This project is a synthesizable Verilog functional example that fans a command to four channels, monitors returned command echoes and current samples, latches per-channel mismatch/short faults, isolates faulted channels, and asserts a combined interrupt while any fault is latched.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Interface timing and behavior

- `command_valid` captures `command_in` on a rising clock edge and marks the command active.
- `command_echo` is four packed `CMD_WIDTH` values; echo bit `i` is qualified by `echo_valid[i]` and compared against the latched command.
- Echo validation is expected on a later cycle after command capture. This simple example has no transaction IDs, handshake queues, or overlapping-command tracking.
- A mismatch sticks in `mismatch_fault[i]`. An echoed `1` where the active command bit is `0`, or current above `CURRENT_LIMIT`, sticks in `short_fault[i]`.
- Each faulted channel is disabled independently. Other healthy outputs continue to carry the last latched command.
- `fault_interrupt` is asserted whenever any sticky fault bit is set. Active-low reset clears the command and all faults.

All threshold values are raw simulation counts; there are no physical current units or sensor scaling assumptions.

## Run the self-checking testbench

Requires Icarus Verilog (`iverilog` and `vvp`):

```sh
make test
make clean
```

The testbench is portable to [EDA Playground](https://www.edaplayground.com/): select Icarus Verilog, use `rod_control_guard.v` as the design source and `tb_rod_control_guard.v` as the testbench, then run. The simulator returns a failing status on the first failed assertion.

## Scope and limitations

This is a host-simulated educational RTL example, not nuclear rod-control firmware or safety-qualified logic. It has no device-specific pin behavior, electrical driver model, transistor fault injection, CDC analysis, synthesis/timing closure, FPGA/ASIC target, hardware-in-the-loop data, or qualification evidence. The current threshold is a simple digital comparison; it does not identify transistor shorts electrically. The interrupt is synchronous to the modeled fault register update, so the design makes no physical interrupt-latency guarantee. Do not deploy it to control equipment.

Independent review is pending; see [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
