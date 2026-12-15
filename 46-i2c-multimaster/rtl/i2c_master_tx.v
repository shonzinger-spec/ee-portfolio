`timescale 1ns/1ps
module i2c_master_tx(
    input clk, input reset,
    input start, input [7:0] tx_data,
    input [15:0] half_period,
    output reg busy, output reg done, output reg acked, output reg arb_lost,
    output reg start_seen, output reg stop_seen,
    inout wire scl, inout wire sda
);
    localparam [3:0] S_IDLE=0, S_START=1, S_DATA_LOW=2, S_DATA_HIGH=3,
                     S_ACK_LOW=4, S_ACK_HIGH=5, S_STOP_LOW=6, S_STOP_HIGH=7,
                     S_STOP_RELEASE=8;
    reg [3:0] state;
    reg [15:0] timer;
    reg [7:0] shift_reg;
    reg [2:0] bit_index;
    reg prev_sda;
    reg scl_drive_low, sda_drive_low;
    wire [15:0] half_limit = (half_period == 0) ? 16'd0 : half_period - 1'b1;

    assign scl = scl_drive_low ? 1'b0 : 1'bz;
    assign sda = sda_drive_low ? 1'b0 : 1'bz;

    always @* begin
        scl_drive_low = 0;
        sda_drive_low = 0;
        case (state)
            S_START: sda_drive_low = 1;
            S_DATA_LOW: begin scl_drive_low = 1; sda_drive_low = !shift_reg[7]; end
            S_DATA_HIGH: sda_drive_low = !shift_reg[7];
            S_ACK_LOW: scl_drive_low = 1;
            S_STOP_LOW: begin scl_drive_low = 1; sda_drive_low = 1; end
            S_STOP_HIGH: sda_drive_low = 1;
            default: begin end
        endcase
    end

    always @(posedge clk) begin
        if (reset) begin
            state <= S_IDLE; timer <= 0; shift_reg <= 0; bit_index <= 0;
            busy <= 0; done <= 0; acked <= 0; arb_lost <= 0;
            start_seen <= 0; stop_seen <= 0; prev_sda <= 1;
        end else begin
            done <= 0; arb_lost <= 0; start_seen <= 0; stop_seen <= 0;
            if (scl && prev_sda && !sda) start_seen <= 1;
            if (scl && !prev_sda && sda) stop_seen <= 1;
            prev_sda <= sda;
            case (state)
                S_IDLE: begin
                    timer <= 0; busy <= 0;
                    if (start && scl && sda) begin
                        shift_reg <= tx_data; bit_index <= 3'd7; acked <= 0;
                        busy <= 1; state <= S_START;
                    end
                end
                S_START: begin
                    if (timer >= half_limit) begin timer <= 0; state <= S_DATA_LOW; end
                    else timer <= timer + 1'b1;
                end
                S_DATA_LOW: begin
                    if (timer >= half_limit) begin timer <= 0; state <= S_DATA_HIGH; end
                    else timer <= timer + 1'b1;
                end
                S_DATA_HIGH: begin
                    if (!scl) timer <= 0;
                    else if (timer >= half_limit) begin
                        timer <= 0;
                        if (shift_reg[7] && !sda) begin
                            // Arbitration loser releases the bus without a STOP.
                            arb_lost <= 1; busy <= 0; state <= S_IDLE;
                        end else if (bit_index == 0) state <= S_ACK_LOW;
                        else begin shift_reg <= {shift_reg[6:0],1'b0}; bit_index <= bit_index - 1'b1; state <= S_DATA_LOW; end
                    end else timer <= timer + 1'b1;
                end
                S_ACK_LOW: begin
                    if (timer >= half_limit) begin timer <= 0; state <= S_ACK_HIGH; end
                    else timer <= timer + 1'b1;
                end
                S_ACK_HIGH: begin
                    if (!scl) timer <= 0;
                    else if (timer >= half_limit) begin acked <= !sda; timer <= 0; state <= S_STOP_LOW; end
                    else timer <= timer + 1'b1;
                end
                S_STOP_LOW: begin
                    if (timer >= half_limit) begin timer <= 0; state <= S_STOP_HIGH; end
                    else timer <= timer + 1'b1;
                end
                S_STOP_HIGH: begin
                    if (!scl) timer <= 0;
                    else if (timer >= half_limit) begin timer <= 0; state <= S_STOP_RELEASE; end
                    else timer <= timer + 1'b1;
                end
                S_STOP_RELEASE: begin
                    if (timer >= half_limit) begin timer <= 0; done <= 1; busy <= 0; state <= S_IDLE; end
                    else timer <= timer + 1'b1;
                end
                default: begin state <= S_IDLE; timer <= 0; busy <= 0; end
            endcase
        end
    end
endmodule
