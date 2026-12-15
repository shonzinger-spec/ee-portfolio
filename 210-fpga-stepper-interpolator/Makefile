IVERILOG ?= iverilog
VVP ?= vvp
BUILD_DIR ?= /tmp/stepper210-build

.PHONY: test elaborate clean

test: elaborate
	$(VVP) $(BUILD_DIR)/tb_stepper4_bresenham.vvp

elaborate:
	mkdir -p $(BUILD_DIR)
	$(IVERILOG) -g2001 -Wall -s stepper4_bresenham -o $(BUILD_DIR)/dut.vvp rtl/stepper4_bresenham.v
	$(IVERILOG) -g2001 -Wall -s tb_stepper4_bresenham -o $(BUILD_DIR)/tb_stepper4_bresenham.vvp rtl/stepper4_bresenham.v tb/tb_stepper4_bresenham.v

clean:
	rm -rf $(BUILD_DIR)
