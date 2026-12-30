# Quad-redundant command monitor — RTL example

## In plain words

**How can a controller notice a failed output when the device echoes the right command?**

1. The digital circuit keeps four copies of the command, one per channel, and collects both the returned command and a current sample from each.
2. It checks the copies, the echoed data and the current separately, then records faults on the affected channels. A channel that stops answering is also a fault.
3. Compare the enable bits with the combined interrupt. The interrupt says a fault exists, while the bits show which channels the logic isolated.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#200)** · [View the testbench script](scripts/waveform.sh)

Each rod lights up when its corresponding enable bit is set. The testbench records logic only.

[![Redundant command monitor · Signal · Time (ns)](../docs/motion/200.gif)](https://shonzinger-spec.github.io/ee-portfolio/#200)

**Reading the results**

Compare the command and echo signals first, then inspect the mismatch, short-circuit and timeout flags with `channel_enable`. The trace distinguishes a bad response on one channel from the shared indication that something needs attention.

## Implementation

This project is a synthesizable Verilog functional example that fans a command to four channels, monitors returned command echoes and current samples, latches per-channel mismatch, short and timeout faults, isolates faulted channels, and asserts a combined interrupt while any fault is latched.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Interface timing and behavior

- `command_valid` captures `command_in` into four separate registers on a rising clock edge and marks the command active. A bit counts as set when three of the four copies agree. A copy that differs from that vote faults its own channel.
- `command_echo` is four packed `CMD_WIDTH` values; echo bit `i` is qualified by `echo_valid[i]` and compared against the voted command. Before the first command, the expected echo is zero.
- After reset or a changed command, echoes are ignored for `ECHO_SETTLE` clocks (default 4) so that late echoes of the old command are not judged.
- Each channel must return a judged, correct echo within `ECHO_TIMEOUT` clocks (default 16), or `timeout_fault[i]` sticks. Commands that change faster than the settling time prevent any check, so they also time out.
- This simple example has no transaction IDs or handshake queues.
- A mismatch sticks in `mismatch_fault[i]`. An echoed `1` where the active command bit is `0`, or current above `CURRENT_LIMIT` (default half scale), sticks in `short_fault[i]`.
- Each faulted channel is disabled independently. Other healthy outputs continue to carry the command.
- `fault_interrupt` is asserted whenever any sticky fault bit is set. Active-low reset clears the command and all faults.

All threshold values are raw simulation counts; there are no physical current units or sensor scaling assumptions.

## Run the self-checking testbench

Requires Icarus Verilog (`iverilog` and `vvp`):

```sh
make test
make clean
./tests/negative_gate.sh
./scripts/check_synthesis.sh   # also needs Yosys
```

The testbench is portable to [EDA Playground](https://www.edaplayground.com/): select Icarus Verilog, use `rod_control_guard.v` as the design source and `tb_rod_control_guard.v` as the testbench, then run. The simulator returns a failing status on the first failed assertion.

The four command copies are identical, so a synthesizer would normally merge them. `check_synthesis.sh` confirms that Yosys keeps all four for iCE40: 125 flip-flops with the keep attributes and 101 without.

## Scope and limitations

This is a host-simulated educational RTL example, not nuclear rod-control firmware or safety-qualified logic. It has no device-specific pin behavior, electrical driver model, transistor fault injection, CDC analysis, timing closure, FPGA/ASIC target, hardware-in-the-loop data, or qualification evidence. The current threshold is a simple digital comparison; it does not identify transistor shorts electrically. The interrupt is synchronous to the modeled fault register update, so the design makes no physical interrupt-latency guarantee. Do not deploy it to control equipment.

The command input, clock, reset and voter are shared by all four channels, so a fault there can affect every channel. Reset release must be synchronized to the clock outside this module.

See the [review record](OPUS_REVIEW_REQUIRED.md).
