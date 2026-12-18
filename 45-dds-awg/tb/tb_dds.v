// tb_dds.v - streams 4096 DDS output samples (one per clock) as hex.
// Compile: iverilog -g2012 -Ptb_dds.FTW=32'd104857600 ...
// FTW default = 100 * 2^32 / 4096  ->  FFT bin 100 of 4096.
`timescale 1ns/1ps
module tb_dds #(parameter PB = 12, parameter [31:0] FTW = 32'd104857600) ();
    reg clk = 0;
    reg rst = 1;
    wire signed [11:0] sample;

    dds #(.PB(PB)) dut (
        .clk(clk), .rst(rst), .ftw(FTW), .sample(sample)
    );

    always #5 clk = ~clk;

    integer i;
    initial begin
        repeat (4) @(posedge clk);
        #1 rst = 0;
        for (i = 0; i < 4096; i = i + 1) begin
            @(posedge clk);
            @(negedge clk);          // sample after NBA settled
            $display("SAMP %h", sample[11:0]);
        end
        $display("DONE");
        $finish;
    end
endmodule
