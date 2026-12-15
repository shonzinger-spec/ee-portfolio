`timescale 1ns/1ps
`default_nettype none

module tb_obc_dual_boost_pfc;
    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg reset_n = 1'b0;
    reg enable = 1'b0;
    reg fault = 1'b0;
    reg sample_valid = 1'b0;
    wire sample_ready;
    wire update_done;
    reg signed [15:0] grid_profile_q15 = 16'sd0;
    reg signed [15:0] current_a_q15 = 16'sd0;
    reg signed [15:0] current_b_q15 = 16'sd0;
    reg [15:0] bus_sample_q15 = 16'd0;
    reg [15:0] bus_reference_q15 = 16'd0;
    reg [15:0] duty_feedforward_a_q15 = 16'd0;
    reg [15:0] duty_feedforward_b_q15 = 16'd0;
    wire [15:0] current_reference_q15;
    wire signed [15:0] current_error_a_q15;
    wire signed [15:0] current_error_b_q15;
    wire [15:0] conductance_amplitude_q15;
    wire [15:0] duty_a_q15;
    wire [15:0] duty_b_q15;
    wire pwm_a;
    wire pwm_b;
    reg [15:0] amp_before;
    reg [31:0] expected_product;
    reg [15:0] expected_reference;

    obc_dual_boost_pfc dut (.*);

    task automatic push_sample(
        input signed [15:0] grid_value,
        input signed [15:0] current_a,
        input signed [15:0] current_b,
        input [15:0] bus_value,
        input [15:0] bus_target,
        input [15:0] feedforward_a,
        input [15:0] feedforward_b
    );
        begin
            while (!sample_ready) @(negedge clk);
            @(negedge clk);
            grid_profile_q15 = grid_value;
            current_a_q15 = current_a;
            current_b_q15 = current_b;
            bus_sample_q15 = bus_value;
            bus_reference_q15 = bus_target;
            duty_feedforward_a_q15 = feedforward_a;
            duty_feedforward_b_q15 = feedforward_b;
            sample_valid = 1'b1;
            @(negedge clk);
            sample_valid = 1'b0;
            wait (update_done === 1'b1);
            #1;
        end
    endtask

    task automatic reset_controller;
        begin
            @(negedge clk);
            reset_n = 1'b0;
            enable = 1'b0;
            fault = 1'b0;
            sample_valid = 1'b0;
            repeat (2) @(negedge clk);
            if (duty_a_q15 !== 16'd0 || duty_b_q15 !== 16'd0)
                $fatal(1, "reset did not clear both duty commands");
            reset_n = 1'b1;
            enable = 1'b1;
            @(negedge clk);
        end
    endtask

    initial begin
        #500000;
        $fatal(1, "testbench timed out");
    end

    initial begin
        reset_controller();

        // First update has no established conductance: it exercises the outer
        // bus PI and equal feedforward commands on both interleaved lanes.
        push_sample(16'sh4000, 16'sd0, 16'sd0, 16'd20000, 16'd24000, 16'h4000, 16'h4000);
        if (!update_done || conductance_amplitude_q15 == 0)
            $fatal(1, "bus PI did not produce a bounded positive amplitude");
        if (duty_a_q15 !== 16'h4000 || duty_b_q15 !== 16'h4000)
            $fatal(1, "zero current error did not preserve equal feedforward duties");

        // Check the actual PWM lane phase using the internal carrier state.
        wait (dut.carrier_q == 15'h7fff);
        #1;
        if (pwm_a !== 1'b0 || pwm_b !== 1'b1)
            $fatal(1, "lane B is not half-period interleaved at the carrier peak");

        // The current reference is the Q1.15 product of voltage profile and
        // the conductance amplitude captured before this next sample.
        amp_before = conductance_amplitude_q15;
        expected_product = 32'd16384 * amp_before;
        expected_reference = expected_product >> 15;
        push_sample(16'sh4000, 16'sd0, 16'sd2048, 16'd20000, 16'd24000, 16'h4000, 16'h4000);
        if (current_reference_q15 !== expected_reference)
            $fatal(1, "Q1.15 grid-profile multiplication mismatch: got %0d expected %0d",
                current_reference_q15, expected_reference);
        if (current_error_a_q15 <= current_error_b_q15 || duty_a_q15 <= duty_b_q15)
            $fatal(1, "parallel current loops did not respond independently to lane samples");

        // Rectified profile magnitude must be symmetric for either grid half-cycle.
        amp_before = conductance_amplitude_q15;
        expected_product = 32'd16384 * amp_before;
        expected_reference = expected_product >> 15;
        push_sample(-16'sh4000, 16'sd0, 16'sd0, 16'd20000, 16'd24000, 16'h3000, 16'h3000);
        if (current_reference_q15 !== expected_reference)
            $fatal(1, "negative grid profile did not use its rectified magnitude");

        // Upper saturation: positive current error plus maximum feedforward
        // must clamp rather than wrap the duty output.
        push_sample(16'sh7fff, -16'sh7000, -16'sh7000, 16'd20000, 16'd24000, 16'h7fff, 16'h7fff);
        if (duty_a_q15 !== 16'h7fff || duty_b_q15 !== 16'h7fff)
            $fatal(1, "duty saturation failed");

        // A synchronous fault clears commands and gates PWM; disable remains safe.
        @(negedge clk);
        fault = 1'b1;
        #1;
        if (pwm_a !== 1'b0 || pwm_b !== 1'b0)
            $fatal(1, "fault did not gate PWM outputs");
        @(negedge clk);
        if (duty_a_q15 !== 16'd0 || duty_b_q15 !== 16'd0 || sample_ready !== 1'b0)
            $fatal(1, "fault did not clear duty commands and stop sample acceptance");
        fault = 1'b0;
        enable = 1'b0;
        @(negedge clk);
        if (pwm_a !== 1'b0 || pwm_b !== 1'b0 || duty_a_q15 !== 16'd0 || duty_b_q15 !== 16'd0)
            $fatal(1, "disable did not hold the controller outputs safe");

        $display("PASS: dual-boost PFC reset, profile multiply, independent PI lanes, interleave, saturation, fault, disable");
        $finish;
    end
endmodule

`default_nettype wire
