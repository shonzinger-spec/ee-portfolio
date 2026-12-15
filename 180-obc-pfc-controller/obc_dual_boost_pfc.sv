`timescale 1ns/1ps
`default_nettype none

// Educational dual-lane digital PFC controller. All sample and command
// quantities use normalized Q1.15 unless noted otherwise.
module obc_dual_boost_pfc #(
    parameter logic [15:0] VOLTAGE_KP_Q15 = 16'd1024,
    parameter logic [15:0] VOLTAGE_KI_Q15 = 16'd16,
    parameter logic [15:0] CURRENT_KP_Q15 = 16'd4096,
    parameter logic [15:0] CURRENT_KI_Q15 = 16'd128,
    parameter logic [15:0] CURRENT_AMPLITUDE_MAX_Q15 = 16'd28672
) (
    input  wire                    clk,
    input  wire                    reset_n,
    input  wire                    enable,
    input  wire                    fault,
    input  wire                    sample_valid,
    output wire                    sample_ready,
    output reg                     update_done,
    input  wire signed [15:0]      grid_profile_q15,
    input  wire signed [15:0]      current_a_q15,
    input  wire signed [15:0]      current_b_q15,
    input  wire [15:0]             bus_sample_q15,
    input  wire [15:0]             bus_reference_q15,
    input  wire [15:0]             duty_feedforward_a_q15,
    input  wire [15:0]             duty_feedforward_b_q15,
    output reg  [15:0]             current_reference_q15,
    output reg  signed [15:0]      current_error_a_q15,
    output reg  signed [15:0]      current_error_b_q15,
    output reg  [15:0]             conductance_amplitude_q15,
    output reg  [15:0]             duty_a_q15,
    output reg  [15:0]             duty_b_q15,
    output wire                    pwm_a,
    output wire                    pwm_b
);

    localparam logic [1:0] ST_IDLE   = 2'd0;
    localparam logic [1:0] ST_CALC   = 2'd1;
    localparam logic [1:0] ST_COMMIT = 2'd2;

    reg [1:0] state_q;
    reg [14:0] carrier_q;
    reg signed [15:0] current_integral_a_q;
    reg signed [15:0] current_integral_b_q;
    reg signed [15:0] voltage_integral_q;

    reg signed [15:0] grid_profile_sample_q15;
    reg signed [15:0] current_a_sample_q15;
    reg signed [15:0] current_b_sample_q15;
    reg [15:0] bus_sample_latched_q15;
    reg [15:0] bus_reference_latched_q15;
    reg [15:0] duty_feedforward_a_latched_q15;
    reg [15:0] duty_feedforward_b_latched_q15;

    reg [15:0] current_reference_next_q15;
    reg signed [31:0] current_p_a_q15;
    reg signed [31:0] current_i_a_q15;
    reg signed [31:0] current_p_b_q15;
    reg signed [31:0] current_i_b_q15;
    reg signed [31:0] voltage_p_q15;
    reg signed [31:0] voltage_i_q15;

    wire [15:0] grid_magnitude_q15 = grid_profile_sample_q15[15]
        ? ((grid_profile_sample_q15 == -16'sd32768) ? 16'h7fff : -grid_profile_sample_q15)
        : grid_profile_sample_q15;
    wire [31:0] current_reference_product = grid_magnitude_q15 * conductance_amplitude_q15;
    wire [15:0] current_reference_wire_q15 = current_reference_product[30:15];

    wire signed [16:0] current_error_a_wire =
        $signed({1'b0, current_reference_wire_q15}) - $signed({current_a_sample_q15[15], current_a_sample_q15});
    wire signed [16:0] current_error_b_wire =
        $signed({1'b0, current_reference_wire_q15}) - $signed({current_b_sample_q15[15], current_b_sample_q15});
    wire signed [16:0] voltage_error_wire =
        $signed({1'b0, bus_reference_latched_q15}) - $signed({1'b0, bus_sample_latched_q15});

    wire signed [33:0] current_p_product_a = current_error_a_wire * $signed({1'b0, CURRENT_KP_Q15});
    wire signed [33:0] current_i_product_a = current_error_a_wire * $signed({1'b0, CURRENT_KI_Q15});
    wire signed [33:0] current_p_product_b = current_error_b_wire * $signed({1'b0, CURRENT_KP_Q15});
    wire signed [33:0] current_i_product_b = current_error_b_wire * $signed({1'b0, CURRENT_KI_Q15});
    wire signed [33:0] voltage_p_product = voltage_error_wire * $signed({1'b0, VOLTAGE_KP_Q15});
    wire signed [33:0] voltage_i_product = voltage_error_wire * $signed({1'b0, VOLTAGE_KI_Q15});

    wire signed [31:0] current_integral_a_next = sat_signed_q15(
        $signed(current_integral_a_q) + current_i_a_q15
    );
    wire signed [31:0] current_integral_b_next = sat_signed_q15(
        $signed(current_integral_b_q) + current_i_b_q15
    );
    wire signed [31:0] voltage_integral_next = sat_signed_q15(
        $signed(voltage_integral_q) + voltage_i_q15
    );
    wire signed [31:0] duty_sum_a =
        $signed({1'b0, duty_feedforward_a_latched_q15}) + current_p_a_q15 + current_integral_a_next;
    wire signed [31:0] duty_sum_b =
        $signed({1'b0, duty_feedforward_b_latched_q15}) + current_p_b_q15 + current_integral_b_next;
    wire signed [31:0] amplitude_sum = voltage_integral_next + voltage_p_q15;

    function automatic signed [31:0] sat_signed_q15(input signed [31:0] value);
        begin
            if (value > 32'sd32767)
                sat_signed_q15 = 32'sd32767;
            else if (value < -32'sd32768)
                sat_signed_q15 = -32'sd32768;
            else
                sat_signed_q15 = value;
        end
    endfunction

    function automatic [15:0] sat_duty_q15(input signed [31:0] value);
        begin
            if (value <= 0)
                sat_duty_q15 = 16'd0;
            else if (value >= 32'sd32767)
                sat_duty_q15 = 16'h7fff;
            else
                sat_duty_q15 = value[15:0];
        end
    endfunction

    function automatic [15:0] sat_amplitude_q15(input signed [31:0] value);
        begin
            if (value <= 0)
                sat_amplitude_q15 = 16'd0;
            else if (value >= $signed({1'b0, CURRENT_AMPLITUDE_MAX_Q15}))
                sat_amplitude_q15 = CURRENT_AMPLITUDE_MAX_Q15;
            else
                sat_amplitude_q15 = value[15:0];
        end
    endfunction

    assign sample_ready = (state_q == ST_IDLE) && enable && !fault;

    // The second lane uses the inverse phase of the same sawtooth carrier.
    assign pwm_a = enable && !fault && (carrier_q < duty_a_q15[14:0]);
    assign pwm_b = enable && !fault && ((15'h7fff - carrier_q) < duty_b_q15[14:0]);

    always @(posedge clk or negedge reset_n) begin
        if (!reset_n) begin
            state_q <= ST_IDLE;
            carrier_q <= 15'd0;
            current_integral_a_q <= 16'sd0;
            current_integral_b_q <= 16'sd0;
            voltage_integral_q <= 16'sd0;
            grid_profile_sample_q15 <= 16'sd0;
            current_a_sample_q15 <= 16'sd0;
            current_b_sample_q15 <= 16'sd0;
            bus_sample_latched_q15 <= 16'd0;
            bus_reference_latched_q15 <= 16'd0;
            duty_feedforward_a_latched_q15 <= 16'd0;
            duty_feedforward_b_latched_q15 <= 16'd0;
            current_reference_next_q15 <= 16'd0;
            current_p_a_q15 <= 32'sd0;
            current_i_a_q15 <= 32'sd0;
            current_p_b_q15 <= 32'sd0;
            current_i_b_q15 <= 32'sd0;
            voltage_p_q15 <= 32'sd0;
            voltage_i_q15 <= 32'sd0;
            current_reference_q15 <= 16'd0;
            current_error_a_q15 <= 16'sd0;
            current_error_b_q15 <= 16'sd0;
            conductance_amplitude_q15 <= 16'd0;
            duty_a_q15 <= 16'd0;
            duty_b_q15 <= 16'd0;
            update_done <= 1'b0;
        end else begin
            update_done <= 1'b0;
            carrier_q <= (carrier_q == 15'h7fff) ? 15'd0 : carrier_q + 1'b1;

            if (fault) begin
                state_q <= ST_IDLE;
                current_integral_a_q <= 16'sd0;
                current_integral_b_q <= 16'sd0;
                voltage_integral_q <= 16'sd0;
                current_reference_q15 <= 16'd0;
                current_error_a_q15 <= 16'sd0;
                current_error_b_q15 <= 16'sd0;
                conductance_amplitude_q15 <= 16'd0;
                duty_a_q15 <= 16'd0;
                duty_b_q15 <= 16'd0;
            end else if (!enable) begin
                state_q <= ST_IDLE;
                current_integral_a_q <= 16'sd0;
                current_integral_b_q <= 16'sd0;
                voltage_integral_q <= 16'sd0;
                current_reference_q15 <= 16'd0;
                current_error_a_q15 <= 16'sd0;
                current_error_b_q15 <= 16'sd0;
                conductance_amplitude_q15 <= 16'd0;
                duty_a_q15 <= 16'd0;
                duty_b_q15 <= 16'd0;
            end else begin
                case (state_q)
                    ST_IDLE: begin
                        if (sample_valid) begin
                            grid_profile_sample_q15 <= grid_profile_q15;
                            current_a_sample_q15 <= current_a_q15;
                            current_b_sample_q15 <= current_b_q15;
                            bus_sample_latched_q15 <= bus_sample_q15;
                            bus_reference_latched_q15 <= bus_reference_q15;
                            duty_feedforward_a_latched_q15 <= duty_feedforward_a_q15;
                            duty_feedforward_b_latched_q15 <= duty_feedforward_b_q15;
                            state_q <= ST_CALC;
                        end
                    end
                    ST_CALC: begin
                        current_reference_next_q15 <= current_reference_wire_q15;
                        current_p_a_q15 <= current_p_product_a >>> 15;
                        current_i_a_q15 <= current_i_product_a >>> 15;
                        current_p_b_q15 <= current_p_product_b >>> 15;
                        current_i_b_q15 <= current_i_product_b >>> 15;
                        voltage_p_q15 <= voltage_p_product >>> 15;
                        voltage_i_q15 <= voltage_i_product >>> 15;
                        state_q <= ST_COMMIT;
                    end
                    ST_COMMIT: begin
                        current_integral_a_q <= current_integral_a_next[15:0];
                        current_integral_b_q <= current_integral_b_next[15:0];
                        voltage_integral_q <= voltage_integral_next[15:0];
                        current_reference_q15 <= current_reference_next_q15;
                        current_error_a_q15 <= sat_signed_q15(current_error_a_wire);
                        current_error_b_q15 <= sat_signed_q15(current_error_b_wire);
                        conductance_amplitude_q15 <= sat_amplitude_q15(amplitude_sum);
                        duty_a_q15 <= sat_duty_q15(duty_sum_a);
                        duty_b_q15 <= sat_duty_q15(duty_sum_b);
                        update_done <= 1'b1;
                        state_q <= ST_IDLE;
                    end
                    default: state_q <= ST_IDLE;
                endcase
            end
        end
    end

endmodule

`default_nettype wire
