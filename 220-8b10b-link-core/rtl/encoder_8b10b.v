`timescale 1ns/1ps

// One-symbol-per-cycle 8b/10b encoder. rd_state=0 means negative disparity.
module encoder_8b10b (
    input wire clk,
    input wire rst,
    input wire in_valid,
    input wire [7:0] in_data,
    input wire in_ctrl,
    output wire in_ready,
    output reg [9:0] out_code,
    output reg out_valid,
    output reg out_code_err,
    output reg rd_state
);
    reg [9:0] enc_code;
    reg enc_rd;
    reg enc_valid;
    assign in_ready = 1'b1;

    always @* begin
        enc_code = 10'b0;
        enc_rd = rd_state;
        enc_valid = 1'b0;
        case ({rd_state, in_ctrl, in_data})
`include "encoder_cases.vh"
            default: begin end
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            out_code <= 10'b0;
            out_valid <= 1'b0;
            out_code_err <= 1'b0;
            rd_state <= 1'b0;
        end else begin
            out_valid <= in_valid && enc_valid;
            out_code_err <= in_valid && !enc_valid;
            if (in_valid && enc_valid) begin
                out_code <= enc_code;
                rd_state <= enc_rd;
            end
        end
    end
endmodule
