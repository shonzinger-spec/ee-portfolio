`timescale 1ns/1ps
// Loads programs through the programming port, runs each to HALT, and prints
// the registers and memory for tests/random_programs.py to check.
module tb_random;
    reg clk = 0, reset = 1, imem_we = 0;
    reg [7:0] imem_waddr = 0;
    reg [15:0] imem_wdata = 0;
    wire halted;
    risc8 dut(clk, reset, imem_we, imem_waddr, imem_wdata, halted);
    always #5 clk = ~clk;
    reg [15:0] words [0:255999];
    reg [1023:0] file;
    integer count, program_index, i, cycles;
    initial begin
        if (!$value$plusargs("programs=%s", file) || !$value$plusargs("count=%d", count)) $fatal(1, "missing arguments");
        $readmemh(file, words, 0, count * 256 - 1);
        for (program_index = 0; program_index < count; program_index = program_index + 1) begin
            reset = 1; imem_we = 1;
            for (i = 0; i < 256; i = i + 1) begin
                imem_waddr = i; imem_wdata = words[program_index * 256 + i]; dut.dmem[i] = i * 7 + 3;
                @(negedge clk);
            end
            imem_we = 0; reset = 0; cycles = 0;
            while (!halted && cycles < 4000) begin @(negedge clk); cycles = cycles + 1; end
            repeat (4) @(negedge clk);
            $write("RESULT %0d %0d %0d %0d", halted, cycles, dut.stall_count, dut.branch_count);
            for (i = 0; i < 8; i = i + 1) $write(" %0d", dut.regs[i]);
            for (i = 0; i < 256; i = i + 1) $write(" %0d", dut.dmem[i]);
            $display("");
        end
        $finish;
    end
endmodule
