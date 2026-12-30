`timescale 1ns/1ps

// Follow one wheel across an overlapping sensor pair and report it only once both sensors
// are clear again. Forward is A, A+B, B, clear. Reverse is B, A+B, A, clear. A wheel that
// turns back leaves on the side it came from and is not counted.
//
// Assumes one wheel at a time over a pair: axle spacing must exceed the sensor spacing.
module direction_decoder #(
    // Longest time in any one sensor combination other than clear.
    parameter integer SEQUENCE_TIMEOUT = 40
) (
    input  wire clk,
    input  wire reset,
    input  wire sensor_a,
    input  wire sensor_b,
    output reg  a_then_b_pulse,
    output reg  b_then_a_pulse,
    output wire pending,
    output reg  fault
);
    localparam integer TIMER_WIDTH = (SEQUENCE_TIMEOUT < 2) ? 1 : $clog2(SEQUENCE_TIMEOUT + 1);
    localparam [1:0] CLEAR = 2'b00, ONLY_A = 2'b10, BOTH = 2'b11, ONLY_B = 2'b01;
    wire [1:0] now = {sensor_a, sensor_b};
    reg [1:0] prev;
    reg from_a;      // the wheel arrived on the A side
    reg seen_both;   // the sensors overlapped during this passage
    reg [TIMER_WIDTH-1:0] timer;

    // Covers the clock between the end of a passage and the counter update.
    assign pending = (prev != CLEAR) || a_then_b_pulse || b_then_a_pulse || fault;

    always @(posedge clk) begin
        if (reset) begin
            prev <= CLEAR;
            from_a <= 1'b0;
            seen_both <= 1'b0;
            timer <= {TIMER_WIDTH{1'b0}};
            a_then_b_pulse <= 1'b0;
            b_then_a_pulse <= 1'b0;
            fault <= 1'b0;
        end else begin
            a_then_b_pulse <= 1'b0;
            b_then_a_pulse <= 1'b0;
            if (!fault) begin
                prev <= now;
                if (now == prev) begin
                    if (prev != CLEAR) begin
                        if (timer >= SEQUENCE_TIMEOUT - 1) fault <= 1'b1;
                        else timer <= timer + 1'b1;
                    end
                end else begin
                    timer <= {TIMER_WIDTH{1'b0}};
                    if ((now ^ prev) == 2'b11) begin
                        fault <= 1'b1; // both sensors changed at once: direction unknown
                    end else if (prev == CLEAR) begin
                        from_a <= (now == ONLY_A);
                        seen_both <= 1'b0;
                    end else if (now == BOTH) begin
                        seen_both <= 1'b1;
                    end else if (now == CLEAR) begin
                        if (!seen_both)
                            fault <= 1'b1; // one sensor alone: brushed, or the other has failed
                        else if (from_a && prev == ONLY_B)
                            a_then_b_pulse <= 1'b1;
                        else if (!from_a && prev == ONLY_A)
                            b_then_a_pulse <= 1'b1;
                    end
                end
            end
        end
    end
endmodule
