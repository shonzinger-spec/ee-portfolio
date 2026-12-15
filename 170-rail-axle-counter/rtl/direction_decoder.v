`timescale 1ns/1ps

// Decode one axle as an ordered A/B or B/A sensor transition.
module direction_decoder #(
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
    localparam [1:0] IDLE = 2'd0, WAIT_B = 2'd1, WAIT_A = 2'd2, WAIT_CLEAR = 2'd3;
    localparam integer TIMER_WIDTH = (SEQUENCE_TIMEOUT < 2) ? 1 : $clog2(SEQUENCE_TIMEOUT + 1);
    reg [1:0] state;
    reg [TIMER_WIDTH-1:0] timer;
    reg a_prev;
    reg b_prev;
    wire a_rise = sensor_a && !a_prev;
    wire b_rise = sensor_b && !b_prev;
    assign pending = (state != IDLE);

    always @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            timer <= {TIMER_WIDTH{1'b0}};
            a_prev <= 1'b0;
            b_prev <= 1'b0;
            a_then_b_pulse <= 1'b0;
            b_then_a_pulse <= 1'b0;
            fault <= 1'b0;
        end else begin
            a_prev <= sensor_a;
            b_prev <= sensor_b;
            a_then_b_pulse <= 1'b0;
            b_then_a_pulse <= 1'b0;
            if (!fault) begin
                case (state)
                    IDLE: begin
                        timer <= {TIMER_WIDTH{1'b0}};
                        if (a_rise && b_rise) begin
                            fault <= 1'b1;
                        end else if (a_rise) begin
                            state <= WAIT_B;
                            timer <= {{(TIMER_WIDTH-1){1'b0}},1'b1};
                        end else if (b_rise) begin
                            state <= WAIT_A;
                            timer <= {{(TIMER_WIDTH-1){1'b0}},1'b1};
                        end
                    end
                    WAIT_B: begin
                        if (b_rise && !a_rise) begin
                            a_then_b_pulse <= 1'b1;
                            state <= WAIT_CLEAR;
                            timer <= {TIMER_WIDTH{1'b0}};
                        end else if (a_rise || timer >= SEQUENCE_TIMEOUT - 1) begin
                            fault <= 1'b1;
                        end else begin
                            timer <= timer + 1'b1;
                        end
                    end
                    WAIT_A: begin
                        if (a_rise && !b_rise) begin
                            b_then_a_pulse <= 1'b1;
                            state <= WAIT_CLEAR;
                            timer <= {TIMER_WIDTH{1'b0}};
                        end else if (b_rise || timer >= SEQUENCE_TIMEOUT - 1) begin
                            fault <= 1'b1;
                        end else begin
                            timer <= timer + 1'b1;
                        end
                    end
                    WAIT_CLEAR: begin
                        if (!sensor_a && !sensor_b) begin
                            state <= IDLE;
                            timer <= {TIMER_WIDTH{1'b0}};
                        end else if (timer >= SEQUENCE_TIMEOUT - 1) begin
                            fault <= 1'b1;
                        end else begin
                            timer <= timer + 1'b1;
                        end
                    end
                    default: fault <= 1'b1;
                endcase
            end
        end
    end
endmodule
