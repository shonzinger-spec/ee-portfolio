// line_buffer.v - 2D spatial line buffer for streaming a 3x3 CNN window.
// Three cascaded dual-port shift registers (one per row delay) cache the
// incoming serial pixel stream; the last three entries of each register
// form one row of the sliding 3x3 kernel window, exposed every clock.
// Uses LUTRAM-style shift registers only - no block RAM reads for taps.
// Synthesizable (arrays with constant bounds, simple shift loops).
`timescale 1ns/1ps
module line_buffer #(parameter PIX_W = 8, IMG_W = 8) (
    input  wire                  clk,
    input  wire                  rst,
    input  wire                  dv,       // pixel valid
    input  wire [PIX_W-1:0]      din,
    output wire                  valid,    // 3x3 window valid
    output wire [9*PIX_W-1:0]    window    // 9 pixels, row-major, 3 per row
);
    reg [PIX_W-1:0] lb0 [0:IMG_W-1];   // current row
    reg [PIX_W-1:0] lb1 [0:IMG_W-1];   // one row delayed
    reg [PIX_W-1:0] lb2 [0:IMG_W-1];   // two rows delayed
    integer i;
    reg [15:0] count;                  // pixels accepted
    reg [7:0]  col;                    // column of current pixel

    // combinational window: three newest entries of each row register,
    // row-major (row r-2 first), columns c-2, c-1, c left to right
    assign window = {lb2[2], lb2[1], lb2[0],
                     lb1[2], lb1[1], lb1[0],
                     lb0[2], lb0[1], lb0[0]};
    // valid combinationally from counters updated this edge is awkward;
    // registered version below.  Window itself is combinational.
    reg valid_r;
    assign valid = valid_r;

    always @(posedge clk) begin
        if (rst) begin
            count <= 0;
            col <= 0;
            valid_r <= 0;
            for (i = 0; i < IMG_W; i = i + 1) begin
                lb0[i] <= 0; lb1[i] <= 0; lb2[i] <= 0;
            end
        end else if (dv) begin
            for (i = IMG_W-1; i > 0; i = i - 1) begin
                lb0[i] <= lb0[i-1];
                lb1[i] <= lb1[i-1];
                lb2[i] <= lb2[i-1];
            end
            lb0[0] <= din;
            lb1[0] <= lb0[IMG_W-1];   // cascade: evicted pixel -> next row
            lb2[0] <= lb1[IMG_W-1];
            count <= count + 1;
            // window ending at pixel p=count (pre-edge), col c=col:
            valid_r <= (count >= 2*IMG_W + 2) && (col >= 2);
            if (col == IMG_W - 1) col <= 0;
            else col <= col + 1;
        end else valid_r <= 0;
    end
endmodule
