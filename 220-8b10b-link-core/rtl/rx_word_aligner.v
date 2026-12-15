`timescale 1ns/1ps

// Serial input must already be sampled once per recovered bit clock.
// Searches both K28.5 polarities in a 10-bit sliding window, then emits
// successive 10-bit code groups MSB-first. K28.7 is deliberately not a comma.
module rx_word_aligner (
    input wire clk,
    input wire rst,
    input wire bit_valid,
    input wire serial_bit,
    output reg locked,
    output reg [9:0] code_word,
    output reg code_valid,
    output reg comma_seen,
    output reg [3:0] comma_offset,
    output reg [15:0] framing_error_count
);
    reg [9:0] window;
    reg [3:0] bit_count;
    reg [3:0] search_phase;
    wire [9:0] next_window = {window[8:0], serial_bit};
    wire comma_match = (next_window == 10'b0011111010) ||
                       (next_window == 10'b1100000101);

    always @(posedge clk) begin
        if (rst) begin
            window <= 10'b0;
            bit_count <= 4'b0;
            search_phase <= 4'b0;
            locked <= 1'b0;
            code_word <= 10'b0;
            code_valid <= 1'b0;
            comma_seen <= 1'b0;
            comma_offset <= 4'b0;
            framing_error_count <= 16'b0;
        end else begin
            code_valid <= 1'b0;
            comma_seen <= 1'b0;
            if (bit_valid) begin
                window <= next_window;
                search_phase <= (search_phase == 4'd9) ? 4'b0 : search_phase + 1'b1;
                if (comma_match) begin
                    if (locked && bit_count != 4'd9 && framing_error_count != 16'hffff)
                        framing_error_count <= framing_error_count + 1'b1;
                    locked <= 1'b1;
                    bit_count <= 4'b0;
                    code_word <= next_window;
                    code_valid <= 1'b1;
                    comma_seen <= 1'b1;
                    comma_offset <= (search_phase == 4'd9) ? 4'b0 : search_phase + 1'b1;
                end else if (locked) begin
                    if (bit_count == 4'd9) begin
                        code_word <= next_window;
                        code_valid <= 1'b1;
                        bit_count <= 4'b0;
                    end else begin
                        bit_count <= bit_count + 1'b1;
                    end
                end
            end
        end
    end
endmodule
