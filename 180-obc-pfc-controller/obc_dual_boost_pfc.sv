`timescale 1ns/1ps
`default_nettype none

// Educational dual-lane digital PFC controller. All sample and command
// quantities use normalized Q1.15 unless noted otherwise.
module obc_dual_boost_pfc #(
    parameter logic [15:0] VOLTAGE_KP_Q15 = 16'd1024,
    parameter logic [15:0] VOLTAGE_KI_Q15 = 16'd16,
    parameter logic [15:0] CURRENT_KP_Q15 = 16'd4096,
    parameter logic [15:0] CURRENT_KI_Q15 = 16'd128,
    parameter logic [15:0] CURRENT_AMPLITUDE_MAX_Q15 = 16'd28672,
    // Longest on-time. A boost switch that never opens shorts its inductor.
    parameter logic [15:0] DUTY_MAX_Q15 = 16'd31130,
    // Clocks without an accepted sample before both lanes shut down.
    parameter logic [31:0] SAMPLE_TIMEOUT_CLOCKS = 32'd65536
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
    output wire                    pwm_b,
    output reg                     fault_latched,
    output reg                     sample_stale
);

    localparam logic [1:0] ST_IDLE   = 2'd0;
    localparam logic [1:0] ST_CALC   = 2'd1;
    localparam logic [1:0] ST_COMMIT = 2'd2;

    reg [1:0] state_q;
    reg [14:0] carrier_q;
    // Integrators keep 15 extra fraction bits, so small errors are not lost.
    reg signed [35:0] current_integral_a_q;
    reg signed [35:0] current_integral_b_q;
    reg signed [35:0] voltage_integral_q;
    reg [31:0] sample_age_q;
    // Each lane takes a new duty only at the start of its own carrier period.
    reg [15:0] duty_a_active_q;
    reg [15:0] duty_b_active_q;

    reg signed [15:0] grid_profile_sample_q15;
    reg signed [15:0] current_a_sample_q15;
    reg signed [15:0] current_b_sample_q15;
    reg [15:0] bus_sample_latched_q15;
    reg [15:0] bus_reference_latched_q15;
    reg [15:0] duty_feedforward_a_latched_q15;
    reg [15:0] duty_feedforward_b_latched_q15;

    reg [15:0] current_reference_next_q15;
    reg signed [31:0] current_p_a_q15;
    reg signed [33:0] current_i_a_q30;
    reg signed [31:0] current_p_b_q15;
    reg signed [33:0] current_i_b_q30;
    reg signed [31:0] voltage_p_q15;
    reg signed [33:0] voltage_i_q30;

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

    localparam logic [15:0] DUTY_LIMIT = (DUTY_MAX_Q15 > 16'h7fff) ? 16'h7fff : DUTY_MAX_Q15;
    localparam logic [15:0] AMPLITUDE_LIMIT =
        (CURRENT_AMPLITUDE_MAX_Q15 > 16'h7fff) ? 16'h7fff : CURRENT_AMPLITUDE_MAX_Q15;

    // Proportional and feedforward part of each command.
    wire signed [31:0] duty_base_a = $signed({16'd0, duty_feedforward_a_latched_q15}) + current_p_a_q15;
    wire signed [31:0] duty_base_b = $signed({16'd0, duty_feedforward_b_latched_q15}) + current_p_b_q15;

    wire signed [35:0] current_integral_a_next =
        integrate(current_integral_a_q, current_i_a_q30, duty_base_a, DUTY_LIMIT);
    wire signed [35:0] current_integral_b_next =
        integrate(current_integral_b_q, current_i_b_q30, duty_base_b, DUTY_LIMIT);
    wire signed [35:0] voltage_integral_next =
        integrate(voltage_integral_q, voltage_i_q30, voltage_p_q15, AMPLITUDE_LIMIT);

    wire signed [31:0] duty_sum_a = duty_base_a + round_q30(current_integral_a_next);
    wire signed [31:0] duty_sum_b = duty_base_b + round_q30(current_integral_b_next);
    wire signed [31:0] amplitude_sum = voltage_p_q15 + round_q30(voltage_integral_next);

    // Nearest Q1.15 value, so equal positive and negative errors act equally.
    function automatic signed [31:0] round_q30(input signed [35:0] value);
        reg signed [35:0] shifted;
        begin
            shifted = (value + 36'sd16384) >>> 15;
            round_q30 = shifted[31:0];
        end
    endfunction

    // Anti-windup: a step may bring the output to its limit but not push past it.
    function automatic signed [35:0] integrate(
        input signed [35:0] held, input signed [33:0] step, input signed [31:0] base, input [15:0] limit
    );
        reg signed [35:0] sum;
        reg signed [35:0] at_top;
        reg signed [35:0] at_zero;
        begin
            sum = held + step;
            at_zero = -(36'(base) <<< 15);
            at_top = at_zero + $signed({5'd0, limit, 15'd0});
            if (step > 0 && sum > at_top)
                integrate = (held > at_top) ? held : at_top;
            else if (step < 0 && sum < at_zero)
                integrate = (held < at_zero) ? held : at_zero;
            else if (sum > 36'sd1073709056)
                integrate = 36'sd1073709056;
            else if (sum < -36'sd1073741824)
                integrate = -36'sd1073741824;
            else
                integrate = sum;
        end
    endfunction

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

    function automatic [15:0] clamp_command(input signed [31:0] value, input [15:0] limit);
        begin
            if (value <= 0)
                clamp_command = 16'd0;
            else if (value >= $signed({16'd0, limit}))
                clamp_command = limit;
            else
                clamp_command = value[15:0];
        end
    endfunction

    // A fault stays latched until the controller is disabled with the fault gone.
    wire running = enable && !fault && !fault_latched;

    assign sample_ready = (state_q == ST_IDLE) && running;

    // An update takes three clocks, so a shorter timeout would never let one finish.
    localparam logic [31:0] TIMEOUT_LAST = (SAMPLE_TIMEOUT_CLOCKS < 4) ? 32'd3 : SAMPLE_TIMEOUT_CLOCKS - 32'd1;
    wire accepted = sample_ready && sample_valid;
    wire timed_out = !accepted && (sample_age_q == TIMEOUT_LAST);

    // The second lane uses the same sawtooth, half a period later.
    wire [14:0] carrier_b = carrier_q + 15'h4000;
    assign pwm_a = running && (carrier_q < duty_a_active_q[14:0]);
    assign pwm_b = running && (carrier_b < duty_b_active_q[14:0]);

    always @(posedge clk or negedge reset_n) begin
        if (!reset_n) begin
            state_q <= ST_IDLE;
            carrier_q <= 15'd0;
            current_integral_a_q <= 36'sd0;
            current_integral_b_q <= 36'sd0;
            voltage_integral_q <= 36'sd0;
            grid_profile_sample_q15 <= 16'sd0;
            current_a_sample_q15 <= 16'sd0;
            current_b_sample_q15 <= 16'sd0;
            bus_sample_latched_q15 <= 16'd0;
            bus_reference_latched_q15 <= 16'd0;
            duty_feedforward_a_latched_q15 <= 16'd0;
            duty_feedforward_b_latched_q15 <= 16'd0;
            current_reference_next_q15 <= 16'd0;
            current_p_a_q15 <= 32'sd0;
            current_i_a_q30 <= 34'sd0;
            current_p_b_q15 <= 32'sd0;
            current_i_b_q30 <= 34'sd0;
            voltage_p_q15 <= 32'sd0;
            voltage_i_q30 <= 34'sd0;
            current_reference_q15 <= 16'd0;
            current_error_a_q15 <= 16'sd0;
            current_error_b_q15 <= 16'sd0;
            conductance_amplitude_q15 <= 16'd0;
            duty_a_q15 <= 16'd0;
            duty_b_q15 <= 16'd0;
            duty_a_active_q <= 16'd0;
            duty_b_active_q <= 16'd0;
            sample_age_q <= 32'd0;
            fault_latched <= 1'b0;
            sample_stale <= 1'b0;
            update_done <= 1'b0;
        end else begin
            update_done <= 1'b0;
            carrier_q <= carrier_q + 1'b1;
            if (carrier_q == 15'h7fff) duty_a_active_q <= duty_a_q15;
            if (carrier_b == 15'h7fff) duty_b_active_q <= duty_b_q15;

            if (fault) fault_latched <= 1'b1;
            else if (!enable) fault_latched <= 1'b0;

            // A stale shutdown ends with the next accepted sample, from cleared integrators.
            if (!running || accepted) begin
                sample_age_q <= 32'd0;
                sample_stale <= 1'b0;
            end else if (timed_out) sample_stale <= 1'b1;
            else sample_age_q <= sample_age_q + 1'b1;

            if (!running || timed_out) begin
                state_q <= ST_IDLE;
                current_integral_a_q <= 36'sd0;
                current_integral_b_q <= 36'sd0;
                voltage_integral_q <= 36'sd0;
                current_reference_q15 <= 16'd0;
                current_error_a_q15 <= 16'sd0;
                current_error_b_q15 <= 16'sd0;
                conductance_amplitude_q15 <= 16'd0;
                duty_a_q15 <= 16'd0;
                duty_b_q15 <= 16'd0;
                duty_a_active_q <= 16'd0;
                duty_b_active_q <= 16'd0;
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
                        current_p_a_q15 <= (current_p_product_a + 34'sd16384) >>> 15;
                        current_i_a_q30 <= current_i_product_a;
                        current_p_b_q15 <= (current_p_product_b + 34'sd16384) >>> 15;
                        current_i_b_q30 <= current_i_product_b;
                        voltage_p_q15 <= (voltage_p_product + 34'sd16384) >>> 15;
                        voltage_i_q30 <= voltage_i_product;
                        state_q <= ST_COMMIT;
                    end
                    ST_COMMIT: begin
                        current_integral_a_q <= current_integral_a_next;
                        current_integral_b_q <= current_integral_b_next;
                        voltage_integral_q <= voltage_integral_next;
                        current_reference_q15 <= current_reference_next_q15;
                        current_error_a_q15 <= sat_signed_q15(current_error_a_wire);
                        current_error_b_q15 <= sat_signed_q15(current_error_b_wire);
                        conductance_amplitude_q15 <= clamp_command(amplitude_sum, AMPLITUDE_LIMIT);
                        duty_a_q15 <= clamp_command(duty_sum_a, DUTY_LIMIT);
                        duty_b_q15 <= clamp_command(duty_sum_b, DUTY_LIMIT);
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
