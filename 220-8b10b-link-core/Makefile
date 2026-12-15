IVERILOG ?= iverilog
VVP ?= vvp
RTL := rtl/encoder_8b10b.v rtl/decoder_8b10b.v rtl/rx_word_aligner.v rtl/serial_rx_8b10b.v rtl/tx_packetizer_8b10b.v
BUILD := build

.PHONY: tables test demo clean

tables:
	python3 tools/gen_tables.py

test: tables
	mkdir -p $(BUILD)
	python3 tests/test_reference_vectors.py
	$(IVERILOG) -g2005 -Wall -I rtl -s tb_link_core -o $(BUILD)/tb_link_core.vvp $(RTL) tests/tb_link_core.v
	$(VVP) $(BUILD)/tb_link_core.vvp
	$(IVERILOG) -g2005 -Wall -I rtl -s tb_packetizer -o $(BUILD)/tb_packetizer.vvp $(RTL) tests/tb_packetizer.v
	$(VVP) $(BUILD)/tb_packetizer.vvp

demo: test
	@echo "Demo sequence: K28.5 / K29.7 delimiters around payload; serial receiver acquires comma and decodes D.0.0."

clean:
	rm -rf $(BUILD)
