// tb_lfsr.v - inline simulation testbench for the LFSR BIST block.
// WIDTH=16: runs the full 2^16-1 cycle, reports period, output-bit
// balance, 8-bit histogram uniformity, first-64-bit golden word.
// WIDTH=32/64: runs 1e6 cycles, reports golden word, balance, zero-state.
// Compile: iverilog -g2012 -P tb_lfsr.WIDTH=32 -P tb_lfsr.SEED=32'h1 ...
`timescale 1ns/1ps
module tb_lfsr #(parameter WIDTH = 16, parameter [63:0] SEED = 64'h1) ();
    reg clk = 0;
    reg rst = 1;
    reg load = 0;
    wire [WIDTH-1:0] state;
    wire bit_out;

    lfsr #(.WIDTH(WIDTH)) dut (
        .clk(clk), .rst(rst), .load(load),
        .seed(SEED[WIDTH-1:0]), .state(state), .bit_out(bit_out)
    );

    always #5 clk = ~clk;

    integer i;
    reg [63:0] gold;
    integer ones, period, zero_seen;
    integer bin [0:255];
    integer binmin, binmax;

    initial begin
        for (i = 0; i < 256; i = i + 1) bin[i] = 0;
        ones = 0; gold = 0; period = -1; zero_seen = 0;
        binmin = 1000000; binmax = 0;
        repeat (4) @(posedge clk);
        #1 rst = 0; load = 1;
        @(posedge clk);          // state <- SEED
        #1 load = 0;
        if (WIDTH == 16) begin
            for (i = 0; i < 65535; i = i + 1) begin
                @(posedge clk);
                @(negedge clk);      // sample after NBA settled
                if (i < 64) gold = {gold[62:0], bit_out};
                if (bit_out) ones = ones + 1;
                if (state == 0) zero_seen = 1;
                bin[state >> 8] = bin[state >> 8] + 1;
                if (state == SEED[WIDTH-1:0] && period < 0) period = i + 1;
            end
            for (i = 0; i < 256; i = i + 1) begin
                if (bin[i] < binmin) binmin = bin[i];
                if (bin[i] > binmax) binmax = bin[i];
            end
            $display("PERIOD %0d", period);
            $display("BINMIN %0d", binmin);
            $display("BINMAX %0d", binmax);
            $display("ONES %0d N 65535", ones);
            $display("ZERO %0d", zero_seen);
            $display("GOLD %h", gold);
        end else begin
            for (i = 0; i < 1000000; i = i + 1) begin
                @(posedge clk);
                @(negedge clk);
                if (i < 64) gold = {gold[62:0], bit_out};
                if (bit_out) ones = ones + 1;
                if (state == 0) zero_seen = 1;
            end
            $display("ONES %0d N 1000000", ones);
            $display("ZERO %0d", zero_seen);
            $display("GOLD %h", gold);
        end
        $display("DONE");
        $finish;
    end
endmodule
