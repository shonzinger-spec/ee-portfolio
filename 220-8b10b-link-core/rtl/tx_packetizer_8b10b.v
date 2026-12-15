`timescale 1ns/1ps

// Example packet convention: K28.5 start, payload D.x.y bytes, K29.7 end.
// This framing is illustrative and is not an Ethernet/PCIe/Fibre Channel format.
module tx_packetizer_8b10b (
    input wire clk,
    input wire rst,
    input wire packet_start,
    output wire packet_ready,
    input wire payload_valid,
    output wire payload_ready,
    input wire [7:0] payload_data,
    input wire payload_last,
    output wire [9:0] tx_code,
    output wire tx_valid,
    output wire tx_code_err,
    output wire packet_busy
);
    localparam IDLE = 2'd0, PAYLOAD = 2'd1, END_PACKET = 2'd2;
    reg [1:0] state;
    reg enc_valid;
    reg enc_ctrl;
    reg [7:0] enc_data;
    wire enc_ready;
    wire enc_rd;

    assign packet_ready = (state == IDLE);
    assign payload_ready = (state == PAYLOAD) && enc_ready;
    assign packet_busy = (state != IDLE);

    always @* begin
        enc_valid = 1'b0;
        enc_ctrl = 1'b0;
        enc_data = payload_data;
        case (state)
            IDLE: if (packet_start) begin
                enc_valid = 1'b1;
                enc_ctrl = 1'b1;
                enc_data = 8'hbc; // K28.5 start delimiter
            end
            PAYLOAD: if (payload_valid) begin
                enc_valid = 1'b1;
                enc_data = payload_data;
            end
            END_PACKET: begin
                enc_valid = 1'b1;
                enc_ctrl = 1'b1;
                enc_data = 8'hfd; // K29.7 end delimiter
            end
            default: begin end
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
        end else begin
            case (state)
                IDLE: if (packet_start && enc_ready) state <= PAYLOAD;
                PAYLOAD: if (payload_valid && payload_ready && payload_last) state <= END_PACKET;
                END_PACKET: if (enc_ready) state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end

    encoder_8b10b encoder (
        .clk(clk), .rst(rst), .in_valid(enc_valid), .in_data(enc_data), .in_ctrl(enc_ctrl),
        .in_ready(enc_ready), .out_code(tx_code), .out_valid(tx_valid),
        .out_code_err(tx_code_err), .rd_state(enc_rd)
    );
endmodule
