IVERILOG ?= iverilog
VVP ?= vvp

.PHONY: test clean

test:
	$(IVERILOG) -g2012 -Wall -s tb_obc_dual_boost_pfc -o /tmp/prompt180-pfc.vvp obc_dual_boost_pfc.sv tb_obc_dual_boost_pfc.sv
	$(VVP) /tmp/prompt180-pfc.vvp

clean:
	rm -f /tmp/prompt180-pfc.vvp
