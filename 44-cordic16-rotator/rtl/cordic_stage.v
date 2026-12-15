`timescale 1ns/1ps
module cordic_stage #(
    parameter integer SHIFT = 0,
    parameter signed [31:0] ATAN_BAM = 32'sd0
)(
    input clk, input reset,
    input signed [31:0] x_in, input signed [31:0] y_in, input signed [31:0] z_in,
    output reg signed [31:0] x_out, output reg signed [31:0] y_out, output reg signed [31:0] z_out
);
    always @(posedge clk) begin
        if (reset) begin x_out <= 0; y_out <= 0; z_out <= 0; end
        else if (z_in >= 0) begin
            x_out <= x_in - (y_in >>> SHIFT);
            y_out <= y_in + (x_in >>> SHIFT);
            z_out <= z_in - ATAN_BAM;
        end else begin
            x_out <= x_in + (y_in >>> SHIFT);
            y_out <= y_in - (x_in >>> SHIFT);
            z_out <= z_in + ATAN_BAM;
        end
    end
endmodule
