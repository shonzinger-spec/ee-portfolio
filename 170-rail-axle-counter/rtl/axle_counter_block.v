`timescale 1ns/1ps

// Functional corridor axle counter. Entry portal A->B enters; exit portal A->B exits.
module axle_counter_block #(
    parameter integer FILTER_TICKS = 3,
    parameter integer SEQUENCE_TIMEOUT = 40,
    parameter integer COUNT_WIDTH = 8,
    parameter integer MAX_AXLES = 255   // must fit in COUNT_WIDTH bits
) (
    input  wire clk,
    input  wire reset,
    input  wire entry_sensor_a_async,
    input  wire entry_sensor_b_async,
    input  wire exit_sensor_a_async,
    input  wire exit_sensor_b_async,
    // High while the sensor electronics report themselves healthy: {exit_b, exit_a, entry_b, entry_a}.
    input  wire [3:0] sensor_ok_async,
    // Synchronous to clk. A new press states that the section has been checked and is empty.
    input  wire section_verified_clear,
    output reg  [COUNT_WIDTH-1:0] count_in,        // running totals; these wrap
    output reg  [COUNT_WIDTH-1:0] count_out,
    output reg  [COUNT_WIDTH-1:0] occupancy_count,
    output reg  awaiting_verification,
    output reg  fault,
    output wire signal_lockout
);
    wire entry_a;
    wire entry_b;
    wire exit_a;
    wire exit_b;
    wire entry_ab;
    wire entry_ba;
    wire exit_ab;
    wire exit_ba;
    wire entry_fault;
    wire exit_fault;
    wire entry_pending;
    wire exit_pending;
    wire axle_enters = entry_ab || exit_ba;
    wire axle_leaves = entry_ba || exit_ab;
    wire [COUNT_WIDTH-1:0] count_difference = count_in - count_out;
    reg [3:0] ok_meta;
    reg [3:0] ok_stable;
    reg [1:0] ok_settle;
    reg verified_prev;

    sensor_filter #(.FILTER_TICKS(FILTER_TICKS)) f_entry_a(clk, reset, entry_sensor_a_async, entry_a);
    sensor_filter #(.FILTER_TICKS(FILTER_TICKS)) f_entry_b(clk, reset, entry_sensor_b_async, entry_b);
    sensor_filter #(.FILTER_TICKS(FILTER_TICKS)) f_exit_a(clk, reset, exit_sensor_a_async, exit_a);
    sensor_filter #(.FILTER_TICKS(FILTER_TICKS)) f_exit_b(clk, reset, exit_sensor_b_async, exit_b);

    direction_decoder #(.SEQUENCE_TIMEOUT(SEQUENCE_TIMEOUT)) d_entry(
        clk, reset, entry_a, entry_b, entry_ab, entry_ba, entry_pending, entry_fault);
    direction_decoder #(.SEQUENCE_TIMEOUT(SEQUENCE_TIMEOUT)) d_exit(
        clk, reset, exit_a, exit_b, exit_ab, exit_ba, exit_pending, exit_fault);

    always @(posedge clk) begin
        if (reset) begin
            count_in <= {COUNT_WIDTH{1'b0}};
            count_out <= {COUNT_WIDTH{1'b0}};
            occupancy_count <= {COUNT_WIDTH{1'b0}};
            awaiting_verification <= 1'b1;
            fault <= 1'b0;
            ok_meta <= 4'b0000;
            ok_stable <= 4'b0000;
            ok_settle <= 2'd0;
            verified_prev <= 1'b1; // a button held through reset is not a new press
        end else begin
            ok_meta <= sensor_ok_async;
            ok_stable <= ok_meta;
            if (ok_settle != 2'd2) ok_settle <= ok_settle + 1'b1;
            verified_prev <= section_verified_clear;

            // A reset forgets how many axles are inside, so it cannot declare the section clear.
            if (section_verified_clear && !verified_prev && !fault && occupancy_count == 0
                && !entry_pending && !exit_pending)
                awaiting_verification <= 1'b0;

            if (entry_fault || exit_fault || count_difference != occupancy_count
                || (ok_settle == 2'd2 && ok_stable != 4'b1111)) begin
                fault <= 1'b1;
            end else if (!fault) begin
                if (axle_leaves && occupancy_count == 0) begin
                    fault <= 1'b1;
                end else if (axle_enters && !axle_leaves && occupancy_count >= MAX_AXLES) begin
                    fault <= 1'b1;
                end else begin
                    if (axle_enters) count_in <= count_in + 1'b1;
                    if (axle_leaves) count_out <= count_out + 1'b1;
                    if (axle_enters && !axle_leaves) occupancy_count <= occupancy_count + 1'b1;
                    if (axle_leaves && !axle_enters) occupancy_count <= occupancy_count - 1'b1;
                end
            end
        end
    end

    // Fail-safe functional intent: occupied or uncertain means lockout asserted. Either
    // record of occupancy is enough, so one corrupted count cannot show the section clear.
    assign signal_lockout = reset || fault || awaiting_verification || (occupancy_count != 0)
                            || (count_difference != 0) || entry_pending || exit_pending;
endmodule
