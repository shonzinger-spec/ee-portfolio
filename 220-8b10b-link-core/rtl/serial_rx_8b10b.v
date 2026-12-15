`timescale 1ns/1ps

// Digital word aligner + 8b/10b decoder. No analog CDR is implemented here.
module serial_rx_8b10b (
    input wire clk,
    input wire rst,
    input wire bit_valid,
    input wire serial_bit,
    output wire locked,
    output wire [3:0] comma_offset,
    output wire comma_pulse,
    output wire byte_valid,
    output wire [7:0] byte_data,
    output wire byte_ctrl,
    output wire code_error,
    output wire disparity_error,
    output reg [15:0] code_error_count,
    output reg [15:0] disparity_error_count,
    output wire [15:0] framing_error_count
);
    wire [9:0] aligned_code;
    wire aligned_valid;
    wire decoder_valid;
    wire decoder_code_err;
    wire decoder_disp_err;
    wire decoder_rd;

    rx_word_aligner aligner (
        .clk(clk), .rst(rst), .bit_valid(bit_valid), .serial_bit(serial_bit),
        .locked(locked), .code_word(aligned_code), .code_valid(aligned_valid),
        .comma_seen(comma_pulse), .comma_offset(comma_offset),
        .framing_error_count(framing_error_count)
    );
    decoder_8b10b decoder (
        .clk(clk), .rst(rst), .in_valid(aligned_valid), .in_code(aligned_code),
        .out_data(byte_data), .out_ctrl(byte_ctrl), .out_valid(decoder_valid),
        .out_code_err(decoder_code_err), .out_disp_err(decoder_disp_err), .rd_state(decoder_rd)
    );
    assign byte_valid = decoder_valid;
    assign code_error = decoder_code_err;
    assign disparity_error = decoder_disp_err;

    always @(posedge clk) begin
        if (rst) begin
            code_error_count <= 16'b0;
            disparity_error_count <= 16'b0;
        end else begin
            if (decoder_code_err && code_error_count != 16'hffff)
                code_error_count <= code_error_count + 1'b1;
            if (decoder_disp_err && disparity_error_count != 16'hffff)
                disparity_error_count <= disparity_error_count + 1'b1;
        end
    end
endmodule
