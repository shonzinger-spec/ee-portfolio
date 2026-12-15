`timescale 1ns/1ps

// Functional corridor axle counter. Entry portal A->B enters; exit portal A->B exits.
module axle_counter_block #(
    parameter integer FILTER_TICKS = 3,
    parameter integer SEQUENCE_TIMEOUT = 40,
    parameter integer COUNT_WIDTH = 8,
    parameter integer MAX_AXLES = 255
) (
    input  wire clk,
    input  wire reset,
    input  wire entry_sensor_a_async,
    input  wire entry_sensor_b_async,
    input  wire exit_sensor_a_async,
    input  wire exit_sensor_b_async,
    output reg  [COUNT_WIDTH-1:0] count_in,
    output reg  [COUNT_WIDTH-1:0] count_out,
    output reg  [COUNT_WIDTH-1:0] occupancy_count,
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
            fault <= 1'b0;
        end else if (entry_fault || exit_fault) begin
            fault <= 1'b1;
        end else if (!fault) begin
            if (axle_enters && axle_leaves) begin
                fault <= 1'b1;
            end else if (axle_enters) begin
                if (occupancy_count >= MAX_AXLES || count_in == {COUNT_WIDTH{1'b1}}) begin
                    fault <= 1'b1;
                end else begin
                    occupancy_count <= occupancy_count + 1'b1;
                    count_in <= count_in + 1'b1;
                end
            end else if (axle_leaves) begin
                if (occupancy_count == 0 || count_out == {COUNT_WIDTH{1'b1}}) begin
                    fault <= 1'b1;
                end else begin
                    occupancy_count <= occupancy_count - 1'b1;
                    count_out <= count_out + 1'b1;
                end
            end
        end
    end

    // Fail-safe functional intent: occupied or uncertain means lockout asserted.
    assign signal_lockout = reset || fault || (occupancy_count != 0) || entry_pending || exit_pending;
endmodule
