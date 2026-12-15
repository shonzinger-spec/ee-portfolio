IVERILOG ?= iverilog
VVP ?= vvp

.PHONY: test negative-gate clean

test:
	$(IVERILOG) -g2012 -Wall -s tb_dc_power_telemetry -o /tmp/prompt190-telemetry.vvp dc_power_telemetry.v tb_dc_power_telemetry.v
	$(VVP) /tmp/prompt190-telemetry.vvp

negative-gate:
	sh tests/negative_gate.sh

clean:
	rm -f /tmp/prompt190-telemetry.vvp /tmp/prompt190-mutant.v /tmp/prompt190-mutant.vvp
