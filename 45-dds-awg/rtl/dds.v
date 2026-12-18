// dds.v - Direct Digital Synthesis arbitrary waveform generator.
// 32-bit phase accumulator increments by the frequency tuning word (FTW)
// every clock; the top PB bits index a sine look-up ROM (structural ROM,
// initialized once - infers block ROM on FPGA).  Output is a signed
// OUT_W-bit sample.  Synthesizable (no delays, constant ROM init).
`timescale 1ns/1ps
module dds #(parameter PHASE = 32, parameter PB = 12, parameter OUT_W = 12) (
    input  wire                  clk,
    input  wire                  rst,
    input  wire [PHASE-1:0]      ftw,      // frequency tuning word
    output reg  signed [OUT_W-1:0] sample
);
    localparam N = 1 << PB;
    reg [PHASE-1:0] acc;
    reg [OUT_W-1:0] rom [0:N-1];
    integer i;
    initial begin
        for (i = 0; i < N; i = i + 1)
            rom[i] = $sin(2.0 * 3.14159265358979 * i / N) * ((1 << (OUT_W-1)) - 1);
    end

    always @(posedge clk) begin
        if (rst) begin
            acc    <= {PHASE{1'b0}};
            sample <= {OUT_W{1'b0}};
        end else begin
            sample <= $signed(rom[acc[PHASE-1 -: PB]]);   // phase truncation
            acc    <= acc + ftw;
        end
    end
endmodule
