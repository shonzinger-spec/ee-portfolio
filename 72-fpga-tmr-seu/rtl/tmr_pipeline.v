`timescale 1ns/1ps

// The three replicas are logically identical, so a synthesizer may merge them and remove
// the redundancy. These attributes ask Yosys and Vivado to keep them separate.
(* keep_hierarchy = "yes", DONT_TOUCH = "yes" *)
module pipeline_core (
    input  wire        clk,
    input  wire        rst,
    input  wire [15:0] data_in,
    input  wire [15:0] upset_mask,
    input  wire [15:0] feedback_state,
    output reg  [15:0] state_out
);
    reg [15:0] data_d1, data_d2, data_d3;

    always @(posedge clk) begin
        if (rst) begin
            data_d1   <= 16'd0;
            data_d2   <= 16'd0;
            data_d3   <= 16'd0;
            state_out <= 16'd0;
        end else begin
            data_d1 <= data_in;
            data_d2 <= data_d1;
            data_d3 <= data_d2;
            // Cross-coupled majority feedback scrubs one bad replica after
            // each clock while preserving voted computation state.
            state_out <= (feedback_state + data_d3) ^ upset_mask;
        end
    end
endmodule

module tmr_pipeline (
    input  wire        clk,
    input  wire        rst,
    input  wire [15:0] data_in,
    input  wire [15:0] upset_a,
    input  wire [15:0] upset_b,
    input  wire [15:0] upset_c,
    output wire [15:0] state_a,
    output wire [15:0] state_b,
    output wire [15:0] state_c,
    output wire [15:0] voted_state
);
    pipeline_core a (.clk(clk), .rst(rst), .data_in(data_in), .upset_mask(upset_a), .feedback_state(voted_state), .state_out(state_a));
    pipeline_core b (.clk(clk), .rst(rst), .data_in(data_in), .upset_mask(upset_b), .feedback_state(voted_state), .state_out(state_b));
    pipeline_core c (.clk(clk), .rst(rst), .data_in(data_in), .upset_mask(upset_c), .feedback_state(voted_state), .state_out(state_c));

    assign voted_state = (state_a & state_b) | (state_b & state_c) | (state_a & state_c);
endmodule
