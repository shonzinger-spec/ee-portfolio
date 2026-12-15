`timescale 1ns/1ps

// Two-flop synchronizer followed by a consecutive-sample stability filter.
module sensor_filter #(
    parameter integer FILTER_TICKS = 3
) (
    input  wire clk,
    input  wire reset,
    input  wire sensor_async,
    output reg  sensor_clean
);
    localparam integer COUNT_WIDTH = (FILTER_TICKS < 2) ? 1 : $clog2(FILTER_TICKS + 1);
    reg sync_meta;
    reg sync_stable;
    reg [COUNT_WIDTH-1:0] stable_count;

    always @(posedge clk) begin
        if (reset) begin
            sync_meta <= 1'b0;
            sync_stable <= 1'b0;
            sensor_clean <= 1'b0;
            stable_count <= {COUNT_WIDTH{1'b0}};
        end else begin
            sync_meta <= sensor_async;
            sync_stable <= sync_meta;
            if (sync_stable == sensor_clean) begin
                stable_count <= {COUNT_WIDTH{1'b0}};
            end else if (stable_count >= FILTER_TICKS - 1) begin
                sensor_clean <= sync_stable;
                stable_count <= {COUNT_WIDTH{1'b0}};
            end else begin
                stable_count <= stable_count + 1'b1;
            end
        end
    end
endmodule
