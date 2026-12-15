IVERILOG ?= iverilog
VVP ?= vvp
SIM ?= /tmp/rod_control_guard_sim

.PHONY: test clean

test: $(SIM)
	$(VVP) $(SIM)

$(SIM): rod_control_guard.v tb_rod_control_guard.v
	$(IVERILOG) -g2012 -Wall -s tb_rod_control_guard -o $(SIM) rod_control_guard.v tb_rod_control_guard.v

clean:
	rm -f $(SIM)
