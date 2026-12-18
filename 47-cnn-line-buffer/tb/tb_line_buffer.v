// tb_line_buffer.v - streams an IMG_W x IMG_H test image (pixel = index)
// through the line buffer and prints every valid 3x3 window plus counts.
// Compile: iverilog -g2012 -Ptb_line_buffer.IMG_W=8 -Ptb_line_buffer.IMG_H=6 ...
`timescale 1ns/1ps
module tb_line_buffer #(parameter IMG_W = 8, IMG_H = 6, PIX_W = 8) ();
    reg clk = 0;
    reg rst = 1;
    reg dv = 0;
    reg [PIX_W-1:0] din = 0;
    wire valid;
    wire [9*PIX_W-1:0] window;

    line_buffer #(.PIX_W(PIX_W), .IMG_W(IMG_W)) dut (
        .clk(clk), .rst(rst), .dv(dv), .din(din),
        .valid(valid), .window(window)
    );

    always #5 clk = ~clk;

    integer p, nvalid, nfed;
    initial begin
        nvalid = 0; nfed = 0;
        repeat (4) @(posedge clk);
        #1 rst = 0;
        for (p = 0; p < IMG_W * IMG_H; p = p + 1) begin
            #1 dv = 1; din = p[PIX_W-1:0];
            @(posedge clk);
            #1 dv = 0;
            nfed = nfed + 1;
            @(negedge clk);          // sample after NBA settled
            if (valid) begin
                nvalid = nvalid + 1;
                $display("WIN %h", window);
            end
        end
        $display("NFED %0d", nfed);
        $display("NVALID %0d", nvalid);
        $display("DONE");
        $finish;
    end
endmodule
