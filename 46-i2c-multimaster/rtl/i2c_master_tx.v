`timescale 1ns/1ps
// Sends one byte as an I2C master on a bus that other masters may share.
// Hold start until busy rises; it is ignored while another master owns the bus.
module i2c_master_tx #(
    // Both lines high for this many clocks means an idle bus, even without a
    // STOP. It must exceed the longest SCL high time of any master.
    parameter [15:0] IDLE_CLOCKS = 16'd5000
)(
    input clk, input reset,
    input start, input [7:0] tx_data,
    input [15:0] half_period,          // clk cycles per SCL half; below 8 counts as 8
    output reg busy, output reg done, output reg acked, output reg arb_lost,
    output reg start_seen, output reg stop_seen,
    output bus_busy,                   // another transfer, or the gap after one
    inout wire scl, inout wire sda
);
    localparam [2:0] S_IDLE=0, S_START=1, S_LOW=2, S_HIGH=3, S_RELEASE=4;
    localparam [3:0] ACK_SLOT=8, STOP_SLOT=9;  // slots 0 to 7 carry data
    reg [2:0] state;
    reg [3:0] slot;
    reg [15:0] timer, free_timer;
    reg [7:0] shift_reg;
    reg high_seen, transfer, scl_low, sda_low;
    reg scl_meta, scl_in, sda_meta, sda_in, prev_scl, prev_sda;
    wire [15:0] limit = (half_period < 16'd8) ? 16'd7 : half_period - 1'b1;
    wire bus_start = scl_in && prev_scl && prev_sda && !sda_in;
    wire bus_stop = scl_in && prev_scl && !prev_sda && sda_in;
    wire bus_free = !transfer && free_timer >= limit;
    wire half_over = timer >= limit;

    assign scl = scl_low ? 1'b0 : 1'bz;
    assign sda = sda_low ? 1'b0 : 1'bz;
    assign bus_busy = !bus_free;

    // The pins come from other clock domains.
    always @(posedge clk) begin
        if (reset) {scl_meta, scl_in, sda_meta, sda_in, prev_scl, prev_sda} <= 6'b111111;
        else {scl_meta, scl_in, sda_meta, sda_in, prev_scl, prev_sda} <= {scl, scl_meta, sda, sda_meta, scl_in, sda_in};
    end

    // Follow every transfer on the bus, whoever sends it. The bus is free once
    // both lines have been high for a half period after a STOP. After a reset a
    // transfer may be under way, so wait for its STOP or for IDLE_CLOCKS.
    always @(posedge clk) begin
        if (reset) begin
            transfer <= 1; free_timer <= 0; start_seen <= 0; stop_seen <= 0;
        end else begin
            start_seen <= bus_start; stop_seen <= bus_stop;
            if (bus_start) transfer <= 1;
            else if (bus_stop || free_timer >= IDLE_CLOCKS) transfer <= 0;
            if (!scl_in || !sda_in || bus_stop) free_timer <= 0;
            else if (free_timer != 16'hffff) free_timer <= free_timer + 1'b1;
        end
    end

    always @(posedge clk) begin
        if (reset) begin
            state <= S_IDLE; slot <= 0; timer <= 0; shift_reg <= 0; high_seen <= 0;
            busy <= 0; done <= 0; acked <= 0; arb_lost <= 0; scl_low <= 0; sda_low <= 0;
        end else begin
            done <= 0; arb_lost <= 0;
            if (!half_over) timer <= timer + 1'b1;
            case (state)
                S_IDLE: if (start && bus_free) begin
                    shift_reg <= tx_data; slot <= 0; acked <= 0; busy <= 1;
                    sda_low <= 1; timer <= 0; state <= S_START;
                end
                // A master that started with us may pull SCL low first.
                S_START: if (half_over || !scl_in) begin
                    scl_low <= 1; timer <= 0; state <= S_LOW;
                end
                S_LOW: begin
                    // SDA changes only in the middle of the low half.
                    if (timer == (limit >> 1))
                        sda_low <= (slot == STOP_SLOT) || (slot != ACK_SLOT && !shift_reg[7]);
                    if (half_over) begin
                        scl_low <= 0; timer <= 0; high_seen <= 0; state <= S_HIGH;
                    end
                end
                S_HIGH: begin
                    // The high half starts when the line is really high, and the
                    // first master to end it ends it for all.
                    if (!scl_in && !high_seen) timer <= 0;
                    if (scl_in) begin
                        high_seen <= 1;
                        if (slot == ACK_SLOT) acked <= !sda_in;
                    end
                    if (scl_in && slot < ACK_SLOT && !sda_low && !sda_in) begin
                        // Another master is sending 0: release both lines, no STOP.
                        arb_lost <= 1; busy <= 0; scl_low <= 0; sda_low <= 0; state <= S_IDLE;
                    end else if (slot == STOP_SLOT && high_seen && !scl_in) begin
                        // Another master is still sending.
                        arb_lost <= 1; busy <= 0; sda_low <= 0; state <= S_IDLE;
                    end else if (slot == STOP_SLOT && scl_in && high_seen && half_over) begin
                        sda_low <= 0; timer <= 0; state <= S_RELEASE;
                    end else if (high_seen && (half_over || !scl_in)) begin
                        scl_low <= 1; timer <= 0; state <= S_LOW; slot <= slot + 1'b1;
                        if (slot < ACK_SLOT) shift_reg <= {shift_reg[6:0], 1'b0};
                    end
                end
                S_RELEASE: if (bus_stop) begin
                    done <= 1; busy <= 0; state <= S_IDLE;
                end else if (!scl_in) begin
                    arb_lost <= 1; busy <= 0; state <= S_IDLE;
                end
                default: begin state <= S_IDLE; busy <= 0; scl_low <= 0; sda_low <= 0; end
            endcase
        end
    end
endmodule
