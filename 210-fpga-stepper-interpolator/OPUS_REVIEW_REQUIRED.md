# Opus review required

Please independently review this RTL before it is described as verified FPGA work.

- Check Verilog-2001 compatibility, signed absolute-value width, accumulator widths, and exact counts for the most-negative input.
- Check DDA event distribution and prove each accumulator remains in `[0, major_len)` for accepted commands.
- Inspect start/ready/busy/done sequencing, ignored starts while busy, direction setup interval, and step pulse high/low timing.
- Rerun `make test` and add adversarial vectors or parameter values if useful.
- Review parameter and tick-period arithmetic for overflow or invalid values.
- Confirm all public claims stay limited to RTL simulation/elaboration; no synthesis, timing closure, FPGA board, drive, machine, safety, or certification evidence has been provided.

Status: Codex Icarus checks completed; Yosys synthesis was unavailable; independent Opus review is pending.
