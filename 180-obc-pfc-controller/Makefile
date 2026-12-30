IVERILOG ?= iverilog
VVP ?= vvp

.PHONY: test clean

test:
	$(IVERILOG) -g2012 -Wall -s tb_obc_dual_boost_pfc -o /tmp/obc-pfc.vvp obc_dual_boost_pfc.sv tb_obc_dual_boost_pfc.sv
	$(VVP) /tmp/obc-pfc.vvp

clean:
	rm -f /tmp/obc-pfc.vvp
