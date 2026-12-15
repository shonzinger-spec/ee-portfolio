`timescale 1ns/1ps

// One-symbol-per-cycle 8b/10b decoder. rd_state=0 means negative disparity.
module decoder_8b10b (
    input wire clk,
    input wire rst,
    input wire in_valid,
    input wire [9:0] in_code,
    output reg [7:0] out_data,
    output reg out_ctrl,
    output reg out_valid,
    output reg out_code_err,
    output reg out_disp_err,
    output reg rd_state
);
    reg [7:0] dec_data;
    reg dec_ctrl;
    reg dec_rd;
    reg dec_valid;
    reg dec_other_rd_valid;

    always @* begin
        dec_data = 8'b0;
        dec_ctrl = 1'b0;
        dec_rd = rd_state;
        dec_valid = 1'b0;
        dec_other_rd_valid = 1'b0;
        case ({rd_state, in_code})
`include "decoder_cases.vh"
            default: begin
                case (in_code)
`include "decoder_other_rd_cases.vh"
                    default: begin end
                endcase
            end
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            out_data <= 8'b0;
            out_ctrl <= 1'b0;
            out_valid <= 1'b0;
            out_code_err <= 1'b0;
            out_disp_err <= 1'b0;
            rd_state <= 1'b0;
        end else begin
            out_valid <= in_valid && dec_valid;
            out_code_err <= in_valid && !dec_valid && !dec_other_rd_valid;
            out_disp_err <= in_valid && !dec_valid && dec_other_rd_valid;
            if (in_valid && dec_valid) begin
                out_data <= dec_data;
                out_ctrl <= dec_ctrl;
                rd_state <= dec_rd;
            end
        end
    end
endmodule
