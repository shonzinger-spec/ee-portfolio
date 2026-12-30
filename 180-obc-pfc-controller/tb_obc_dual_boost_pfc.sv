`timescale 1ns/1ps
`default_nettype none

module tb_obc_dual_boost_pfc;
    localparam integer PERIOD = 32768;
    localparam integer TIMEOUT = 110000;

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
    wire fault_latched;
    wire sample_stale;

    obc_dual_boost_pfc #(.SAMPLE_TIMEOUT_CLOCKS(TIMEOUT)) dut (.*);

    integer checks = 0;
    task check(input ok, input [8*60-1:0] what);
        begin
            checks = checks + 1;
            if (ok !== 1'b1) $fatal(1, "FAIL: %0s at %0t", what, $time);
        end
    endtask

    // ---- Reference model: whole-number arithmetic written from the README, not from the RTL. ----
    longint m_ia, m_ib, m_iv, m_amp, m_ref, m_da, m_db;

    function automatic longint nearest(input longint v);  // v / 32768, halves upward
        nearest = (v >= 0) ? (v + 16384) / 32768 : -((-v + 16383) / 32768);
    endfunction
    function automatic longint clamp(input longint v, input longint lo, input longint hi);
        clamp = (v < lo) ? lo : (v > hi) ? hi : v;
    endfunction
    function automatic longint step_integral(input longint i, input longint step, input longint base, input longint top);
        // A step may carry the command to its limit, never beyond, and never backward.
        longint next;
        next = clamp(i + step, -64'sd32768 * 32768, 64'sd32767 * 32768);
        if (step > 0) step_integral = (i >= (top - base) * 32768) ? i : clamp(next, i, (top - base) * 32768);
        else if (step < 0) step_integral = (i <= -base * 32768) ? i : clamp(next, -base * 32768, i);
        else step_integral = i;
    endfunction

    task model_reset;
        begin m_ia = 0; m_ib = 0; m_iv = 0; m_amp = 0; m_ref = 0; m_da = 0; m_db = 0; end
    endtask
    task model_step;
        longint g, ea, eb, ev, base;
        begin
            g = grid_profile_q15;
            if (g < 0) g = -g;
            if (g > 32767) g = 32767;
            m_ref = (g * m_amp) / 32768;
            ea = m_ref - current_a_q15;
            eb = m_ref - current_b_q15;
            ev = longint'(bus_reference_q15) - longint'(bus_sample_q15);
            base = duty_feedforward_a_q15 + nearest(ea * 4096);
            m_ia = step_integral(m_ia, ea * 128, base, 31130);
            m_da = clamp(base + nearest(m_ia), 0, 31130);
            base = duty_feedforward_b_q15 + nearest(eb * 4096);
            m_ib = step_integral(m_ib, eb * 128, base, 31130);
            m_db = clamp(base + nearest(m_ib), 0, 31130);
            base = nearest(ev * 1024);
            m_iv = step_integral(m_iv, ev * 16, base, 28672);
            m_amp = clamp(base + nearest(m_iv), 0, 28672);
            check(current_reference_q15 == m_ref, "current reference matches the model");
            check(current_error_a_q15 == clamp(ea, -32768, 32767), "lane A error matches the model");
            check(current_error_b_q15 == clamp(eb, -32768, 32767), "lane B error matches the model");
            check(conductance_amplitude_q15 == m_amp, "current request matches the model");
            check(duty_a_q15 == m_da, "lane A duty matches the model");
            check(duty_b_q15 == m_db, "lane B duty matches the model");
        end
    endtask

    integer latency;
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
            if (clk) @(negedge clk);
            #1;
            check(sample_ready, "ready for a sample");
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
            latency = 1;
            while (!update_done && latency < 10) begin
                check(!sample_ready, "not ready while calculating");
                @(negedge clk);
                latency = latency + 1;
            end
            check(latency == 3, "update after three clocks");
            model_step;
        end
    endtask

    task restart;
        begin
            @(negedge clk);
            enable = 1'b0;
            fault = 1'b0;
            @(negedge clk);
            enable = 1'b1;
            model_reset;
            @(negedge clk);
        end
    endtask

    // ---- PWM: measured from the pins over whole periods. ----
    integer now = 0;
    integer rise_a, rise_b, rises_a, rises_b, high_a, high_b;
    reg last_a = 1'b0, last_b = 1'b0;
    always @(negedge clk) begin
        now = now + 1;
        if (pwm_a && !last_a) begin rise_a = now; rises_a = rises_a + 1; end
        if (pwm_b && !last_b) begin rise_b = now; rises_b = rises_b + 1; end
        high_a = high_a + pwm_a;
        high_b = high_b + pwm_b;
        last_a = pwm_a;
        last_b = pwm_b;
    end
    task clear_counts;
        begin rises_a = 0; rises_b = 0; high_a = 0; high_b = 0; end
    endtask

    task check_pwm(input [15:0] duty);
        begin
            restart;
            push_sample(0, 0, 0, 24000, 24000, duty, duty);
            repeat (2 * PERIOD - 10) @(negedge clk);
            #1 clear_counts;
            repeat (PERIOD) @(negedge clk);
            #1;
            check(high_a == duty && high_b == duty, "on-time equals the duty command");
            check(rises_a == 1 && rises_b == 1, "one pulse per period");
            check(((rise_b - rise_a + 2 * PERIOD) % PERIOD) == PERIOD / 2, "lanes start half a period apart");
        end
    endtask

    integer k, n;
    initial begin
        #900_000_000;
        $fatal(1, "FAIL: testbench timed out");
    end

    initial begin
        model_reset;
        clear_counts;
        repeat (3) @(negedge clk);
        check(!sample_ready && !pwm_a && !pwm_b && !update_done && !fault_latched && !sample_stale, "quiet in reset");
        check(duty_a_q15 == 0 && duty_b_q15 == 0 && conductance_amplitude_q15 == 0, "cleared by reset");
        reset_n = 1'b1;
        @(negedge clk);
        check(!sample_ready, "not ready while disabled");
        enable = 1'b1;
        #1 check(sample_ready, "ready once enabled");
        @(negedge clk);

        // Hand-worked samples. Bus 4000 low: 4000*1024/32768 = 125, plus 4000*16/32768 = 1.95 -> 127.
        push_sample(16'sh4000, 0, 0, 20000, 24000, 16'h4000, 16'h4000);
        check(conductance_amplitude_q15 == 127 && duty_a_q15 == 16'h4000, "first update by hand");
        // Half of 127 -> 63. Lane B measures 2048: error -1985, P -248, I -7.75 -> 16384-256.
        push_sample(16'sh4000, 0, 2048, 20000, 24000, 16'h4000, 16'h4000);
        check(current_reference_q15 == 63 && current_error_b_q15 == -1985 && duty_b_q15 == 16128, "second update by hand");
        // The other half-cycle gives the same positive reference.
        k = conductance_amplitude_q15 / 2;
        push_sample(-16'sh4000, 0, 0, 20000, 24000, 16'h3000, 16'h3000);
        check(current_reference_q15 == k, "negative half-cycle is rectified");
        push_sample(-16'sd32768, 0, 0, 20000, 24000, 16'h3000, 16'h3000);
        push_sample(16'sh7fff, -16'sh7000, -16'sh7000, 20000, 24000, 16'h7fff, 16'hffff);
        check(duty_a_q15 == 31130 && duty_b_q15 == 31130, "duty stops at its limit");

        // Small errors act equally in both directions.
        restart;
        repeat (4096) push_sample(0, -1, 1, 23990, 24000, 16000, 16000);
        check(duty_a_q15 == 16016 && duty_b_q15 == 15984, "current error of one accumulates both ways");
        check(conductance_amplitude_q15 == 20, "small bus shortfall is corrected");
        repeat (4096) push_sample(0, 1, -1, 24010, 24000, 16000, 16000);
        check(conductance_amplitude_q15 == 0 && duty_a_q15 == 16000 && duty_b_q15 == 16000, "and comes back the same way");

        // No windup: a long limit does not delay the way back.
        restart;
        repeat (3000) push_sample(0, -20000, 20000, 30000, 24000, 16000, 16000);
        check(duty_a_q15 == 31130 && duty_b_q15 == 0 && conductance_amplitude_q15 == 0, "commands at their limits");
        n = 0;
        while (conductance_amplitude_q15 == 0 && n < 100) begin
            push_sample(0, 2000, -2000, 20000, 24000, 16000, 16000);
            n = n + 1;
        end
        check(n == 1, "current request returns at once");
        check(duty_a_q15 < 31130 && duty_b_q15 > 0, "duties leave their limits at once");
        repeat (9000) push_sample(16'sh7fff, 0, 0, 0, 65535, 0, 0);
        check(conductance_amplitude_q15 == 28672, "current request stops at its limit");
        repeat (2200) push_sample(16'sh7fff, 0, 0, 0, 2000, 0, 0);
        push_sample(16'sh7fff, 0, 0, 0, 65535, 0, 0);
        check(conductance_amplitude_q15 == 28672, "a sudden error cannot pass the limit");

        // Random samples in mixed directions against the reference model.
        for (k = 0; k < 20000; k = k + 1) begin
            if (k % 2000 == 0) restart;
            if (k % 3 == 0) push_sample($urandom, $urandom, $urandom, $urandom, $urandom, $urandom, $urandom);
            else push_sample($urandom, $signed($urandom % 4000) - 2000, $signed($urandom % 4000) - 2000,
                             23000 + $urandom % 2000, 24000, 8000 + $urandom % 9000, 8000 + $urandom % 9000);
        end

        // Outputs at the pins.
        check_pwm(3277);
        check_pwm(16384);
        check_pwm(24576);
        check_pwm(31130);
        // A command changed mid-pulse waits for the next period of each lane.
        restart;
        push_sample(0, 0, 0, 24000, 24000, 4000, 4000);
        repeat (2 * PERIOD) @(negedge clk);
        while (dut.carrier_q != 8000) @(negedge clk);
        #1 clear_counts;
        push_sample(0, 0, 0, 24000, 24000, 12000, 12000);
        while (dut.carrier_q != 0) @(negedge clk);
        #1 check(rises_a == 0 + pwm_a && rises_b == 1 && high_b == 12000, "duty changes only between pulses");
        while (dut.carrier_b != 13000) @(negedge clk);
        #1 clear_counts;
        push_sample(0, 0, 0, 24000, 24000, 20000, 20000);
        while (dut.carrier_b != 32767) @(negedge clk);
        #1 check(rises_b == 0 && high_b == 0, "lane B also waits for its next period");

        // Fault: outputs stop without waiting for a clock, and stay off until disabled.
        while (!pwm_a) @(negedge clk);
        #1 fault = 1'b1;
        #1 check(!pwm_a && !pwm_b && !sample_ready, "fault stops the outputs at once");
        @(negedge clk);
        fault = 1'b0;
        sample_valid = 1'b1;
        clear_counts;
        repeat (PERIOD + 10) @(negedge clk);
        #1 check(fault_latched && !sample_ready && high_a == 0 && high_b == 0 && duty_a_q15 == 0, "fault stays latched");
        sample_valid = 1'b0;
        fault = 1'b1;
        enable = 1'b0;
        repeat (2) @(negedge clk);
        check(fault_latched, "a present fault cannot be cleared");
        fault = 1'b0;
        @(negedge clk);
        check(!fault_latched, "disabling clears a past fault");
        enable = 1'b1;
        model_reset;
        push_sample(16'sh4000, -500, 500, 20000, 24000, 9000, 9000);  // the model starts from cleared integrators

        // A fault in the middle of a calculation discards it.
        sample_valid = 1'b1;
        @(negedge clk);
        sample_valid = 1'b0;
        fault = 1'b1;
        repeat (4) begin @(negedge clk); check(!update_done && duty_a_q15 == 0, "fault cancels an update"); end
        restart;

        // Disable: off at once, and everything forgotten.
        repeat (50) push_sample(16'sh4000, -5000, 5000, 20000, 24000, 9000, 9000);
        while (!pwm_a) @(negedge clk);
        #1 enable = 1'b0;
        #1 check(!pwm_a && !pwm_b && !sample_ready, "disable stops the outputs at once");
        @(negedge clk);
        check(duty_a_q15 == 0 && duty_b_q15 == 0 && conductance_amplitude_q15 == 0, "disable clears the commands");
        enable = 1'b1;
        model_reset;
        push_sample(16'sh4000, -500, 500, 20000, 24000, 9000, 9000);

        // Samples stop: both lanes shut down, then restart cleanly.
        restart;
        repeat (50) push_sample(16'sh4000, -5000, 5000, 20000, 24000, 20000, 20000);
        repeat (TIMEOUT - 3) @(negedge clk);
        check(!sample_stale && duty_a_q15 != 0, "still running just before the time limit");
        repeat (2) @(negedge clk);
        check(sample_stale && duty_a_q15 == 0 && duty_b_q15 == 0 && conductance_amplitude_q15 == 0, "stale samples stop the lanes");
        clear_counts;
        repeat (PERIOD) @(negedge clk);
        #1 check(high_a == 0 && high_b == 0, "no pulses while stale");
        model_reset;
        push_sample(16'sh4000, -500, 500, 20000, 24000, 9000, 9000);
        check(!sample_stale, "a new sample restarts control");

        $display("PASS: %0d checks", checks);
        $finish;
    end
endmodule

`default_nettype wire
